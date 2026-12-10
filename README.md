# Consulta documental local

Proyecto académico de una aplicación web en Windows para consultar PDF en español mediante modelos locales y verificar las respuestas en sus páginas de origen. El nombre comercial sigue pendiente.

**Estado.** Arquitectura aprobada y PoC de consola ejecutada. La estructura del producto está preparada para la primera entrega de biblioteca e ingestión. El servidor y la interfaz aún están pendientes de implementación.

## Ubicación del trabajo

| Ruta | Responsabilidad |
|---|---|
| [src/consulta_documental](src/consulta_documental/) | Paquete Python del MVP. `api` expone HTTP, `documentos` gestiona el archivo y sus revisiones, `consultas` procesa preguntas, `infraestructura` conecta los recursos locales. |
| [web](web/) | Interfaz del navegador servida por FastAPI. |
| [tests](tests/) | Pruebas unitarias, de integración y de aceptación de extremo a extremo. |
| [poc](poc/) | Experimentos reproducibles, PDF sintéticos y resultados de referencia. |
| [docs](docs/) | Requisitos, decisiones y evidencia técnica. |
| [AGENTS.md](AGENTS.md) | Mapa breve para trabajar por tarea con Codex. |

## Documentación vigente

- [Requisitos y 16 escenarios de aceptación](docs/03-requerimientos-y-reglas.md)
- [Arquitectura, almacenamiento y contrato HTTP](docs/05-arquitectura.md)
- [Estándares de código y pruebas](docs/12-estandares.md)
- [Resultados y reproducción de la PoC](docs/02-viabilidad-y-poc.md)

El [brief inicial](PROYECTO_IA_LOCAL_BRIEF_CODEX.md) conserva el contexto histórico. Las decisiones aprobadas posteriores prevalecen. El paquete `consulta_documental` es un identificador técnico.
