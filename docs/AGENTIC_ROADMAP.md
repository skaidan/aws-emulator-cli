# 🤖 Agentic Roadmap System

Automatización inteligente que analiza cambios detectados diariamente y toma decisiones automáticas sobre el roadmap.

## 🎯 Objetivo

Conectar el sistema de **Daily Changelog** con un **agente inteligente** que:

1. **Detecta** cambios en repositorio upstream (aws-cdk)
2. **Analiza** su relevancia e impacto
3. **Verifica** si ya están en el roadmap
4. **Decide** automáticamente si adoptarlos
5. **Desglosaa** tareas necesarias
6. **Crea issues** automáticas con subtareas

## 🏗️ Arquitectura del Sistema

```
┌─────────────────────────────────────────────────────────────┐
│                   DAILY CHANGELOG                           │
│         (detecta cambios cada 24 horas)                     │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
        ┌──────────────────────────────┐
        │  Workflow Job 1: Changelog   │
        │  - Ejecuta daily_changelog.py│
        │  - Crea GitHub Issue         │
        │  - Output: changelog_data    │
        └──────────────────────────────┘
                       │
                       ↓
        ┌──────────────────────────────┐
        │  Workflow Job 2: Analysis    │ ← 🤖 AGENTE
        │  - Lee changelog_data        │
        │  - Consulta Projects         │
        │  - Analiza impacto           │
        │  - Toma decisión             │
        └──────────────────────────────┘
                       │
                ┌──────┴──────┐
                │             │
                ↓             ↓
     ┌─────────────────┐  ┌──────────────┐
     │  Crear Issue    │  │  Crear Tasks │
     │  en Projects    │  │  (subtareas) │
     └─────────────────┘  └──────────────┘
```

## 📊 Componentes

### 1. **Daily Changelog** (`scripts/daily_changelog.py`)

**Responsabilidad:** Detectar cambios upstream y crearlos

```python
Entrada: Repositorio upstream (aws-cdk)
  ↓
Acción: Analizar commits/PRs/releases últimas 24h
  ↓
Salida: GitHub Issue categorizada
```

**Categorías:**
- ✨ Features (nuevas funcionalidades)
- 🐛 Bug Fixes (correcciones)
- 📚 Documentation (mejoras de docs)
- ⚠️ Breaking Changes (cambios incompatibles)
- 🔧 Dependencies (actualizaciones)

### 2. **Agentic Analyzer** (`scripts/agentic_roadmap_analyzer.py`) 🤖

**Responsabilidad:** Análisis inteligente y decisión automática

```python
Entrada: GitHub Issue del Changelog
  ↓
Acción 1: Leer cambio detectado
Acción 2: Consultar roadmap actual (GitHub Projects)
Acción 3: Evaluar si ya está
  ├─ ✅ Si está → Skip (no duplicar)
  └─ ❌ Si no está → Continuar
Acción 4: Análisis de impacto
  ├─ Tipo de cambio
  ├─ Prioridad
  ├─ Áreas afectadas
  └─ Effort estimado
Acción 5: Decisión de adopción
  ├─ Bugs de seguridad → Siempre adoptar
  ├─ Breaking changes → Revisar manualmente
  ├─ Features → Evaluar alineación
  ├─ Docs → Generalmente adoptar
  └─ Dependencies → Verificar compatibilidad
Acción 6: Generar tareas
  ├─ Review & Assessment
  ├─ Implementation
  ├─ Testing
  ├─ Documentation
  └─ Integration
Acción 7: Crear issue con subtareas
  ↓
Salida: Issue en GitHub Projects + lista de tareas
```

### 3. **GitHub Actions Workflow** (`.github/workflows/daily-changelog.yml`)

**Responsabilidad:** Orquestar ambos jobs

```yaml
Job 1: changelog
  └─ Ejecuta daily_changelog.py
  └─ Crea issue
  └─ Output: changelog_data

Job 2: agentic-analysis (depends: changelog)
  └─ Lee changelog_data
  └─ Ejecuta agentic_roadmap_analyzer.py
  └─ Crea/actualiza issues
```

## 🤖 Lógica del Agente

### Criterios de Decisión

#### Para Bug Fixes
```
Si: "security" en descripción
  → Adoptar inmediatamente (HIGH priority)
Si: Otros bugs
  → Adoptar (MEDIUM priority) para próxima release
```

#### Para Features
```
Si: Se alinea con roadmap actual
  → Adoptar (prioridad según impacto)
Si: No alineado
  → Revisar manualmente
```

#### Para Breaking Changes
```
→ Siempre revisar manualmente
→ Requerir decisión estratégica
```

#### Para Documentation
```
→ Generalmente adoptar (LOW effort)
```

#### Para Dependencies
```
Si: Major update
  → Revisar compatibilidad primero
Si: Minor/Patch
  → Generalmente adoptar
```

### Áreas Afectadas

El agente identifica automáticamente qué áreas del proyecto se ven afectadas:

```python
areas = {
    "Core": ["core", "main", "infrastructure"],
    "Lambda": ["lambda", "function"],
    "S3": ["s3", "storage", "bucket"],
    "Events": ["event", "eventbridge", "sns", "sqs"],
    "Monitoring": ["logs", "cloudwatch", "metrics"],
    "Documentation": ["docs", "readme"],
    "Testing": ["test", "ci", "coverage"],
}
```

### Estimación de Effort

```
Docs              → S (Small)
Bug (no security) → S o M según complejidad
Feature           → M o L según tareas
Breaking change   → XL (requiere planning)
Dependency        → S o M según update type
```

## 📋 Desglose de Tareas

Cada tipo de cambio genera tareas específicas:

### Para Features
```
1. 🔍 Review cambios de feature: [título]
2. 📋 Evaluar impacto en áreas: [áreas]
3. 🔧 Implementar integración de nueva feature
4. 🧪 Escribir tests para cobertura
5. 📚 Actualizar documentación
6. ✅ Validar con awsemu
```

### Para Bug Fixes
```
1. 🔍 Review cambios de bug: [título]
2. 📋 Evaluar impacto en áreas: [áreas]
3. 🐛 Replicar bug en entorno local
4. 🔧 Implementar fix
5. 🧪 Crear test de regresión
6. ✅ Validar que no rompe nada
```

### Para Dependencies
```
1. 🔍 Review cambios de dependency: [título]
2. 📋 Evaluar impacto en áreas: [áreas]
3. 📦 Actualizar dependencia
4. 🧪 Verificar compatibilidad
5. ✅ Correr suite de tests
6. 🔍 Revisar changelog de dependencia
```

### Para Breaking Changes
```
1. 🔍 Review cambios de breaking: [título]
2. ⚠️  Evaluar estrategia de migración
3. 📚 Escribir migration guide
4. 🧪 Crear tests de compatibilidad
5. 🎯 Planear release strategy
```

## 🔄 Flujo Completo

### Día 1 - 09:00 UTC

```
Workflow dispara
  ↓
Job 1: Daily Changelog
  ├─ Detecta 5 cambios en aws-cdk
  ├─ Categoriza: 2 features, 2 bugs, 1 doc
  ├─ Crea issue: "Daily Changelog - 2024-12-04"
  └─ Output: changelog_data (JSON)
  ↓
Job 2: Agentic Analysis
  ├─ Lee los 5 cambios
  ├─ Verifica roadmap actual
  ├─ Análisis de cada uno:
  │  ├─ Feature A: ✅ Adoptar (alineado, HIGH)
  │  ├─ Feature B: ⏸️ Revisar (no alineado)
  │  ├─ Bug A: ✅ Adoptar (security, HIGH)
  │  ├─ Bug B: ✅ Adoptar (normal, MEDIUM)
  │  └─ Doc: ✅ Adoptar (LOW)
  ├─ Crear 4 issues nuevas:
  │  ├─ Issue #101: Feature A (HIGH, effort M)
  │  ├─ Issue #102: Bug A (HIGH, effort S)
  │  ├─ Issue #103: Bug B (MEDIUM, effort S)
  │  └─ Issue #104: Doc (LOW, effort S)
  ├─ Cada issue con:
  │  └─ Checklist de tareas específicas
  └─ Todas en Projects "Development Roadmap"
  ↓
Equipo revisa (1-5 min)
  ├─ 4 issues nuevas creadas automáticamente
  ├─ Algunas ya en "To Review" (auto-add)
  ├─ 1 issue requiere decisión manual
  └─ Roadmap actualizado
```

### Semana - Decisiones

```
Lunes-Viernes
  ├─ Daily: Nuevos cambios detectados
  ├─ Daily: Issues creadas automáticamente
  ├─ Manual: Equipo revisa y organiza
  │  ├─ Mueve HIGH → "In Progress"
  │  ├─ Mueve decididas → "Planned"
  │  └─ Mueve irrelevantes → "Done"
  └─ Manual: Equipo trabaja en tareas
  
Fin de semana
  └─ Preparar release basada en "Done"
```

## 🧪 Verificación

### Test Manual

```bash
# 1. Ejecutar workflow manualmente
gh workflow run daily-changelog.yml

# 2. Ver ejecución
gh workflow view daily-changelog.yml --watch

# 3. Ver issues creadas
gh issue list --label changelog

# 4. Ver projects actualizado
gh project item-list "Development Roadmap" --format json
```

### Verificar Lógica

```bash
# Ver qué cambios se detectarían
git log --since="24 hours ago" --oneline

# Probar script localmente
python scripts/daily_changelog.py
python scripts/agentic_roadmap_analyzer.py
```

## ⚙️ Personalización

### Cambiar Criterios de Decisión

Editar `agentic_roadmap_analyzer.py`:

```python
def _should_adopt_heuristic(self, change: ChangeItem, roadmap_context: str) -> bool:
    # Cambiar lógica aquí
    if change.type == "feature":
        # Tu lógica personalizada
        pass
```

### Cambiar Tareas Generadas

Editar método `_generate_tasks()`:

```python
def _generate_tasks(self, change: ChangeItem, affected_areas: list[str]) -> list[str]:
    tasks = [...]
    if change.type == "feature":
        tasks.extend([
            # Tus tareas personalizadas
        ])
    return tasks
```

### Cambiar Horario

Editar `.github/workflows/daily-changelog.yml`:

```yaml
schedule:
  - cron: '0 9 * * *'   # Cambiar aquí
```

## 🔗 Integración con Proceso

```
Release Planning
      ↑
      │
  GitHub Projects "Development Roadmap"
      ↑
      │
  Agentic Roadmap Analyzer 🤖
      ↑
      │
  Daily Changelog Detector
      ↑
      │
  Upstream Changes (aws-cdk)
```

## 📊 Beneficios

| Aspecto | Beneficio |
|---------|-----------|
| **Automatización** | 0 intervención manual para decisiones simples |
| **Consistencia** | Criterios uniformes aplicados siempre |
| **Velocidad** | Decisiones en segundos, no horas |
| **Auditabilidad** | Razonamiento explicado en cada issue |
| **Escalabilidad** | Funciona con 1 o 100 cambios/día |
| **Inteligencia** | Aprende contexto del proyecto |

## 🎯 Próximas Mejoras

- [ ] Usar Claude API directamente para análisis más sofisticado
- [ ] Machine learning para clasificación de cambios
- [ ] Histórico de decisiones para feedback loop
- [ ] Notificaciones Slack/email de decisiones importantes
- [ ] Dashboard de tendencias de cambios
- [ ] Auto-assignment a team members
- [ ] Integración con CI/CD pipeline

## 📚 Referencia

- **Daily Changelog**: `scripts/daily_changelog.py`
- **Agentic Analyzer**: `scripts/agentic_roadmap_analyzer.py`
- **Workflow**: `.github/workflows/daily-changelog.yml`
- **Roadmap Setup**: `docs/ROADMAP_SETUP.md`

---

**Estado:** ✅ Implementado y listo para usar  
**Última actualización:** 2024-12-03
