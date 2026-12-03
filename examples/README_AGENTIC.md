# Agentic System Examples

Este directorio contiene ejemplos completos y funcionales de **sistemas multi-agente** que puedes probar localmente con AWS Emulator.

## 📚 Ejemplos Disponibles

### 1. **Agentic Orchestration** (Orquestación de 3 Agentes)
📁 **Directorio:** `agentic-system/`

Un sistema completo con:
- **Agente 1 (Orquestador)**: Enruta tareas desde SQS a procesadores
- **Agente 2 (Procesador)**: Lee S3, transforma datos, escribe resultados  
- **Agente 3 (Monitor)**: Audita logs, limpia archivos, publica métricas

**Características:**
✅ Comunicación inter-agentes via SQS + Lambda  
✅ Rastreo de estado en DynamoDB  
✅ Almacenamiento de entrada/salida en S3  
✅ Notificaciones via SNS  
✅ Logging estructurado en CloudWatch  
✅ Tests de integración incluidos  

**Quick Start:**
```bash
cd agentic-system
awsemu up --seed seeds/agentic-orchestration.yaml
awsemu lambda deploy ./orchestrator --name agent-orchestrator
awsemu lambda deploy ./processor --name agent-processor
awsemu lambda deploy ./monitor --name agent-monitor
awsemu exec -- python run_workflow.py
```

**Documentación:**
- [README.md](agentic-system/README.md) - Guía completa
- [QUICK_REFERENCE.md](agentic-system/QUICK_REFERENCE.md) - Snippets de código reutilizable
- [seeds/agentic-orchestration.yaml](agentic-system/seeds/agentic-orchestration.yaml) - Configuración de recursos
- [tests/test_workflow.py](agentic-system/tests/test_workflow.py) - Tests de integración

---

## 📖 Documentación Principal

### Nuevos Documentos

**[docs/agentic-architectures.md](../docs/agentic-architectures.md)** - 🌟 NUEVO
Guía completa con 5 arquitecturas agenticas:
1. **Multi-Agent Orchestration** (3 agentes coordinados)
2. **Fan-Out/Fan-In** (procesamiento paralelo)
3. **Event-Driven Chains** (EventBridge + Lambda)
4. **Fault Injection Testing** (testing de resiliencia)
5. **Real-Time SQS Collaboration** (coordinación en tiempo real)

Cada arquitectura incluye:
- Diagramas de flujo
- Código completo de ejemplo
- Configuración de seed YAML
- Tests de integración
- Mejores prácticas

### Documentos Actualizados

**[docs/agents.md](../docs/agents.md)** 
- Nueva sección sobre sistemas multi-agente
- Referencias a arquitecturas agenticas
- Tabla comparativa de casos de uso

**[README.md](../README.md)**
- Enlace destacado a "Agentic Architectures"
- Menciona trabajar con múltiples agentes

---

## 🎯 Casos de Uso

| Caso | Arquitectura | Archivo |
|------|-------------|---------|
| Procesar datos con 3 agentes | Orchestration | `agentic-system/` |
| Procesar en paralelo | Fan-Out/Fan-In | `docs/agentic-architectures.md` |
| Pipeline de eventos | Event-Driven | `docs/agentic-architectures.md` |
| Coordinar via colas | SQS Chain | `docs/agentic-architectures.md` |
| Testing con fallos | Fault Injection | `docs/agentic-architectures.md` |

---

## 🚀 Comenzar

### Opción 1: Ejecutar el ejemplo completo
```bash
cd agentic-system
awsemu up --seed seeds/agentic-orchestration.yaml
awsemu exec -- python run_workflow.py
```

### Opción 2: Leer la documentación
Comienza por [docs/agentic-architectures.md](../docs/agentic-architectures.md) para entender los patrones.

### Opción 3: Estudiar el código
Revisa los Lambda functions:
- `agentic-system/orchestrator/lambda_function.py`
- `agentic-system/processor/lambda_function.py`
- `agentic-system/monitor/lambda_function.py`

---

## 📝 Estructura de Carpetas

```
aws-emulator-cli/
├── examples/
│   ├── agentic-system/              # 🌟 NUEVO
│   │   ├── orchestrator/            # Agente 1
│   │   ├── processor/               # Agente 2
│   │   ├── monitor/                 # Agente 3
│   │   ├── seeds/                   # Configuración de recursos
│   │   ├── tests/                   # Tests de integración
│   │   ├── README.md                # Guía de uso
│   │   ├── QUICK_REFERENCE.md       # Snippets de código
│   │   ├── awsemu.toml              # Configuración del proyecto
│   │   ├── run_workflow.py          # Script de demostración
│   │   └── pytest.ini               # Configuración de pytest
│   └── ...otros ejemplos
├── docs/
│   ├── agentic-architectures.md     # 🌟 NUEVO - 5 arquitecturas
│   ├── agents.md                    # Actualizado con referencias
│   └── ...otros documentos
└── README.md                        # Actualizado con enlace

```

---

## 🔗 Enlaces Rápidos

**Documentación:**
- [Agentic Architectures](../docs/agentic-architectures.md) - Guía de patrones (20KB+)
- [AI Agents & MCP](../docs/agents.md) - Usar agentes IA
- [Services Reference](../docs/services.md) - APIs AWS disponibles
- [Seeds & Testing](../docs/seeds.md) - Datos reproducibles

**Código:**
- [Complete Example](agentic-system/) - Sistema funcional de 3 agentes
- [Quick Reference](agentic-system/QUICK_REFERENCE.md) - Snippets copy-paste
- [Lambda Functions](agentic-system/orchestrator/) - Código de agentes
- [Tests](agentic-system/tests/) - Ejemplos de testing

**Comandos Útiles:**
```bash
# Explorar el ejemplo
cd agentic-system

# Ver cómo funciona
cat README.md

# Ejecutar
awsemu up --seed seeds/agentic-orchestration.yaml
awsemu exec -- python run_workflow.py

# Debuggear
awsemu proxy start -d --bodies
awsemu logs -f
awsemu watch --table job-status
```

---

## 💡 Tips

1. **Comienza con el README** de `agentic-system/` para entender el flujo
2. **Ejecuta `run_workflow.py`** para ver todo funcionando
3. **Lee `QUICK_REFERENCE.md`** para snippets de código reutilizable
4. **Consulta `docs/agentic-architectures.md`** para otros patrones
5. **Modifica el código** y vuelve a deployar con `awsemu lambda deploy`

---

## 🤔 ¿Preguntas Frecuentes?

**¿Cuál es la diferencia entre este y los otros ejemplos?**  
Los otros ejemplos (bedrock, terraform, etc.) muestran cómo usar servicios individuales.  
Este ejemplo (`agentic-system/`) muestra cómo **coordinar múltiples agentes** que trabajan juntos.

**¿Por dónde empiezo?**  
1. Lee `agentic-system/README.md`
2. Ejecuta `awsemu up --seed seeds/agentic-orchestration.yaml`
3. Luego `awsemu exec -- python run_workflow.py`

**¿Puedo modificar el código?**  
¡Sí! Modifica cualquier Lambda function y redeploya con `awsemu lambda deploy`.  
Los tests en `tests/test_workflow.py` te dirán si rompiste algo.

**¿Cómo lo deploy a AWS?**  
La documentación [agentic-architectures.md](../docs/agentic-architectures.md) tiene una sección "Migration to AWS" con instrucciones.

---

Creado como parte de **aws-emulator-cli** v0.15+  
Para más ayuda: [docs/getting-started.md](../docs/getting-started.md)
