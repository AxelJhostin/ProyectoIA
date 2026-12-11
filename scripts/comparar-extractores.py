"""Compare the MVP extractor with Docling on a local PDF corpus in Windows."""

import argparse
import csv
import ctypes
import hashlib
import json
import os
import platform
import subprocess
import sys
from ctypes import wintypes
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]


class ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("page_faults", wintypes.DWORD),
        *[
            (name, ctypes.c_size_t)
            for name in (
                "peak_working_set",
                "working_set",
                "peak_paged_pool",
                "paged_pool",
                "peak_nonpaged_pool",
                "nonpaged_pool",
                "pagefile",
                "peak_pagefile",
            )
        ],
    ]


def peak_mib() -> float:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    read = psapi.GetProcessMemoryInfo
    read.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD]
    read.restype = wintypes.BOOL
    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if not read(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    return round(counters.peak_working_set / 2**20, 2)


def prepare_engine(engine: str, models: Path | None, max_pages: int):
    if engine == "pypdf":
        sys.path.insert(0, str(ROOT / "src"))
        from consulta_documental.documentos.extraction import extract_pages

        def extract(path: Path):
            return extract_pages(path, "comparacion", max_pages)

        def export(pages):
            return (
                "success",
                {page.number: "\n\n".join(block.text for block in page.blocks) for page in pages},
                {},
            )

    else:
        from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        options = PdfPipelineOptions(
            artifacts_path=models,
            do_ocr=False,
            do_table_structure=True,
            enable_remote_services=False,
            accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU, num_threads=4),
        )
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )

        def extract(path: Path):
            return converter.convert(path, max_num_pages=max_pages, raises_on_error=False)

        def export(result):
            try:
                status = result.status.value
                counts = {
                    "tablas_detectadas": len(result.document.tables),
                    "elementos_sin_procedencia": 0,
                }
                for item, _ in result.document.iterate_items():
                    if not getattr(item, "prov", []):
                        counts["elementos_sin_procedencia"] += 1
                pages = {
                    n: result.document.export_to_markdown(page_no=n, image_placeholder="")
                    for n in sorted(result.document.pages)
                }
                return status, pages, counts
            finally:
                result.input.release()

    return extract, export


def save_json(path: Path, contents: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(contents, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def worker(args, manifest: list[dict]) -> None:
    output = args.salida / args.worker
    output.mkdir()
    start = perf_counter()
    package = {"version": version(args.worker)}
    if args.worker == "docling":
        package.update({name: version(name) for name in ("docling-core", "docling-parse", "torch")})
    extract, export = prepare_engine(args.worker, args.modelos, args.max_paginas)
    report = {
        "motor": args.worker,
        "paquetes": package,
        "preparacion_s": round(perf_counter() - start, 3),
        "documentos": [],
    }
    for repetition in range(1, args.repeticiones + 1):
        for entry in manifest:
            doc_id = entry["id"]
            path = Path(entry["ruta"])
            with path.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != entry["sha256"]:
                    raise RuntimeError(
                        f"El archivo {doc_id} cambió después de crear el manifiesto."
                    )
            start = perf_counter()
            cpu = process_time()
            record = {"id": doc_id, "ronda": repetition}
            try:
                result = extract(path)
            except Exception as exc:
                record.update(estado="error", error=f"{type(exc).__name__}: {exc}")
            else:
                record["extraccion_s"] = round(perf_counter() - start, 4)
                record["cpu_extraccion_s"] = round(process_time() - cpu, 4)
                export_start = perf_counter()
                try:
                    status, pages, counts = export(result)
                    record.update(
                        estado=status,
                        paginas=sorted(pages),
                        paginas_con_texto=[n for n, text in pages.items() if text.strip()],
                        **counts,
                    )
                    if repetition == 1:
                        folder = output / doc_id
                        folder.mkdir()
                        extension = "txt" if args.worker == "pypdf" else "md"
                        for n, text in pages.items():
                            (folder / f"pagina-{n:04d}.{extension}").write_text(
                                text, encoding="utf-8"
                            )
                except Exception as exc:
                    record.update(estado="error_exportacion", error=f"{type(exc).__name__}: {exc}")
                finally:
                    del result
                record["exportacion_s"] = round(perf_counter() - export_start, 4)
            record["total_s"] = round(perf_counter() - start, 4)
            record["pico_working_set_proceso_MiB"] = peak_mib()
            report["documentos"].append(record)
            report["pico_working_set_proceso_MiB"] = record["pico_working_set_proceso_MiB"]
            save_json(output / "resultados.json", report)
            print(
                f"{args.worker} | {doc_id} | ronda {repetition} | {record['estado']} | {record['total_s']:.2f} s",
                flush=True,
            )


def plan(args) -> list[dict]:
    from pypdf import PdfReader

    if not args.corpus.is_dir():
        raise SystemExit("Indica una carpeta con PDF reales para la comparación.")
    documents = sorted(
        path for path in args.corpus.iterdir() if path.is_file() and path.suffix.lower() == ".pdf"
    )
    if not documents:
        raise SystemExit(
            "La carpeta no contiene PDF. Copia los documentos seleccionados y vuelve a ejecutar."
        )
    manifest = []
    for number, path in enumerate(documents, 1):
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        try:
            with path.open("rb") as file:
                reader = PdfReader(file, strict=False)
                pages = len(reader.pages) if not reader.is_encrypted else None
        except Exception:
            # Both engines still report their own result for unreadable inputs.
            pages = None
        if pages is not None and pages > args.max_paginas:
            raise SystemExit(
                f"{path.name} tiene {pages} páginas. El límite común es {args.max_paginas}."
            )
        manifest.append(
            {
                "id": f"pdf-{number:02d}",
                "nombre": path.name,
                "ruta": str(path.resolve()),
                "bytes": path.stat().st_size,
                "sha256": digest,
                "paginas_fisicas": pages,
            }
        )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--modelos", type=Path)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--repeticiones", type=int, default=2, choices=range(1, 6))
    parser.add_argument("--max-paginas", type=int, default=50)
    parser.add_argument(
        "--timeout", type=int, default=900, help="Máximo de segundos por proceso extractor."
    )
    parser.add_argument("--solo-pypdf", action="store_true")
    parser.add_argument("--worker", choices=["pypdf", "docling"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("La medición de memoria de este ensayo requiere Windows.")
    if args.max_paginas < 1 or args.timeout < 1:
        parser.error("Los límites de páginas y tiempo deben ser positivos.")
    if args.worker:
        manifest = json.loads((args.salida / "manifest.json").read_text(encoding="utf-8"))[
            "archivos"
        ]
        worker(args, manifest)
        return 0
    if not args.solo_pypdf and (args.modelos is None or not args.modelos.is_dir()):
        parser.error("Para Docling indica el directorio con los modelos descargados.")
    manifest = plan(args)
    args.salida.mkdir(parents=True, exist_ok=False)
    save_json(
        args.salida / "manifest.json",
        {
            "fecha": datetime.now().astimezone().isoformat(),
            "windows": platform.platform(),
            "python": platform.python_version(),
            "repeticiones": args.repeticiones,
            "max_paginas": args.max_paginas,
            "docling": {"cpu": True, "hilos": 4, "ocr": False, "tablas": True},
            "archivos": manifest,
        },
    )
    summary = {}
    for engine in ["pypdf"] if args.solo_pypdf else ["pypdf", "docling"]:
        command = [sys.executable, "-B", __file__, *sys.argv[1:], "--worker", engine]
        try:
            process = subprocess.run(
                command,
                timeout=args.timeout,
                check=False,
                env={
                    **os.environ,
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                },
            )
            ended = "completo" if process.returncode == 0 else f"error_proceso_{process.returncode}"
        except subprocess.TimeoutExpired:
            ended = "tiempo_limite"
        summary[engine] = {"ejecucion": ended}
        engine_path = args.salida / engine / "resultados.json"
        if engine_path.exists():
            report = json.loads(engine_path.read_text(encoding="utf-8"))
            warm = [
                x["extraccion_s"]
                for x in report["documentos"]
                if x["ronda"] > 1 and x["estado"] == "success"
            ]
            summary[engine].update(
                completados=sum(x["estado"] == "success" for x in report["documentos"]),
                intentos_registrados=len(report["documentos"]),
                mediana_extraccion_rondas_posteriores_s=median(warm) if warm else None,
                pico_working_set_proceso_MiB=report["pico_working_set_proceso_MiB"],
            )
    save_json(args.salida / "resumen.json", summary)
    with (args.salida / "revision.csv").open("w", encoding="utf-8-sig", newline="") as file:
        review = csv.writer(file)
        review.writerow(
            [
                "id",
                "pagina_fisica",
                "aspecto",
                "referencia_en_pdf",
                "pypdf",
                "docling",
                "observaciones",
            ]
        )
        for entry in manifest:
            for aspect in ("texto", "orden_columnas", "titulo", "tabla", "pagina_fisica"):
                review.writerow([entry["id"], "", aspect, "", "", "", ""])
    print(f"Resumen y revisión guardados en {args.salida}")
    expected = len(manifest) * args.repeticiones
    return int(
        any(
            s.get("intentos_registrados") != expected or s["ejecucion"] != "completo"
            for s in summary.values()
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
