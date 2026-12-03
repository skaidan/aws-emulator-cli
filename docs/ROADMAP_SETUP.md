# GitHub Projects Setup Guide for Roadmap Tracking

Este documento explica cómo configurar un GitHub Projects board para visualizar el roadmap y trabajar con los cambios detectados por el daily changelog.

## 🎯 Configuración Rápida

### 1. Crear el GitHub Projects Board

1. Ve a: **Repository → Projects** (o https://github.com/skaidan/aws-emulator-cli/projects)
2. Haz clic en **New project**
3. Nombre: `Development Roadmap`
4. Template: **Table** (es más flexible que Kanban)
5. Click en **Create**

### 2. Configurar las Columnas

Crea estas columnas:

| Columna | Descripción |
|---------|-------------|
| **Backlog** | Ideas y cambios futuros |
| **To Review** | Cambios detectados (auto-added) |
| **Planned** | Cambios confirmados para roadmap |
| **In Progress** | Trabajo actualmente en marcha |
| **Done** | Completado |

O alternativamente (más simple):

```
Backlog → To Review → In Progress → Done
```

### 3. Automatización Básica (GitHub Projects Auto-add)

**Configurar auto-add de issues:**

1. En el Projects board
2. Settings (engranaje arriba a la derecha)
3. **Automation** → "Auto-add to project" → Selecciona "To Review"
4. Apply

**Resultado:** Todas las issues creadas aparecen automáticamente en "To Review"

### 4. Configurar Campos Personalizados (Tabla)

Si usas Table view, añade estos campos:

```
Field Name          | Type      | Values
────────────────────┼───────────┼─────────────────────────
Priority            | Select    | 🔴 High, 🟡 Medium, 🟢 Low
Type                | Select    | Feature, Docs, Bug, Example
Area                | Select    | Core, Docs, Examples, Tests
Effort              | Select    | S, M, L, XL
Status              | Select    | Backlog, Planned, In Progress, Done
Roadmap Version     | Text      | (ej: v0.16, v0.17)
Review Date         | Date      | (auto-set a hoy)
```

## 📋 Workflow de Cambios Detectados

### Diariamente (Automático):

1. **09:00 UTC** → Workflow `daily-changelog.yml` se ejecuta
2. Analiza cambios en las últimas 24h
3. Crea issue con resumen categorizado
4. Issue se etiqueta con `changelog`, `feature`, `docs`, etc.
5. Issue aparece automáticamente en Projects → "To Review" column

### Manualmente (Revisión):

1. Abre el Projects board
2. Mira columna "To Review"
3. Para cada issue:
   - Lee el resumen de cambios
   - Decide: ¿Afecta al roadmap?
   - Si sí: Mueve a "Planned" y asigna a versión
   - Si no: Mueve a "Done" o cierra
4. Asigna Priority, Type, Effort

## 📊 Ejemplo de Tablero

```
┌─────────────────────────────────────────────────────────────────┐
│ Development Roadmap                                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│ Backlog                                                         │
│ ├─ 🔴 Need S3 streaming support (Effort: L)                   │
│ ├─ 🟡 Improve error messages (Effort: M)                      │
│ └─ 🟢 Add more examples (Effort: S)                           │
│                                                                 │
│ To Review                                                       │
│ ├─ [AUTO] Daily Changelog - 2024-12-03 (5 commits)           │
│ │  └─ 📚 Docs: Added agentic architectures                    │
│ │  └─ 🔧 Examples: Added 3-agent system                       │
│ └─ [AUTO] Daily Changelog - 2024-12-02 (3 commits)           │
│    └─ 🐛 Bug: Fixed S3 timeout handling                       │
│                                                                 │
│ Planned (For v0.16)                                           │
│ ├─ 🔴 Implement EventBridge support (Effort: L, v0.16)       │
│ └─ 🟡 Add API Gateway examples (Effort: M, v0.16)            │
│                                                                 │
│ In Progress                                                     │
│ ├─ 🔴 KMS key rotation (Effort: L, v0.15.7)                  │
│ └─ 🟡 Improve proxy debugging (Effort: M, v0.15.7)           │
│                                                                 │
│ Done                                                            │
│ ├─ ✅ Agentic architectures guide (v0.15.4)                  │
│ ├─ ✅ Multi-agent examples (v0.15.4)                         │
│ └─ ✅ Fault injection testing (v0.15.3)                      │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## 🔄 Automatización Adicional (GitHub Actions)

Puedes agregar más automatización si lo deseas. Opciones:

### Opción A: Auto-label y auto-assign

```yaml
# En un workflow adicional
- name: Auto-label changelog issues
  if: github.event.issue.title contains 'Daily Changelog'
  run: |
    gh issue edit ${{ github.event.issue.number }} \
      --add-label changelog,review-me \
      --add-assignee @bot-reviewer
```

### Opción B: Weekly Summary Issue

```yaml
# Crear issue semanal combinada
- name: Weekly roadmap sync
  if: github.event.schedule == '0 9 * * 1'  # Monday
  run: |
    # Create issue with summary of the week
```

### Opción C: Auto-move based on labels

```yaml
- name: Auto-organize projects
  if: github.event.issue.labeled
  run: |
    # Si label es "in-progress" → mueve a "In Progress"
```

## 📝 Configuración en `github/workflows/auto-projects.yml`

Aquí hay un workflow opcional para automatizar aún más:

```yaml
name: Auto-organize Projects

on:
  issues:
    types: [labeled, unlabeled, opened]

permissions:
  contents: read
  issues: write

jobs:
  auto_organize:
    runs-on: ubuntu-latest
    steps:
      - name: Move to 'To Review' if labeled 'changelog'
        if: contains(github.event.issue.labels.*.name, 'changelog')
        run: |
          gh issue edit ${{ github.event.issue.number }} \
            --add-project-v2-field-value=Status -v "To Review"
```

## 💡 Tips & Tricks

### Crear vista filtrada
Puedes crear múltiples vistas del mismo board:

- **View: "High Priority"** → Filter por Priority = High
- **View: "v0.16 Roadmap"** → Filter por Roadmap Version = v0.16
- **View: "To Review"** → Filter por Status = To Review

### Exportar roadmap
```bash
# Usar GitHub CLI para exportar
gh project list --owner skaidan --repo aws-emulator-cli --format json

# O acceder directamente:
# https://github.com/users/skaidan/projects/X/views/X
```

### Integración con README
En tu README.md, puedes añadir un link:

```markdown
## 📋 Roadmap

Ver el [Development Roadmap](https://github.com/skaidan/aws-emulator-cli/projects/X) 
para seguir el progreso.

Cambios detectados diariamente: [`#daily-changelog` label](https://github.com/skaidan/aws-emulator-cli/issues?q=label:changelog)
```

## 🎯 Workflow Completo

```
Día 1: Cambios → Git → Workflow (09:00 UTC)
   ↓
Día 1: Script detecta cambios → Crea issue → Automatiza Projects
   ↓
Día 1-2: Equipo revisa en Projects board
   ↓
Día 2-N: Equipo mueve issues entre columnas
   ↓
Semana: Preparar release basado en columna "Done"
```

## ⚙️ Personalización

### Cambiar horario de ejecución

En `.github/workflows/daily-changelog.yml`:

```yaml
schedule:
  - cron: '30 8 * * *'  # 08:30 UTC
  - cron: '0 17 * * *'  # 17:00 UTC (ejecutar 2 veces)
```

### Cambiar frecuencia

```yaml
schedule:
  - cron: '0 9 * * 1'   # Lunes a las 09:00 (semanal)
  - cron: '0 9 * * *'   # Diario a las 09:00
```

### Filtrar cambios a revisar

Edita `scripts/daily_changelog.py`:

```python
# Ignorar cambios en archivos específicos
ignore_patterns = [
    "*.pyc",
    ".github/workflows/",
    "README.md"
]
```

## 🔗 Recursos Útiles

- [GitHub Projects Documentation](https://docs.github.com/en/issues/planning-and-tracking-with-projects)
- [GitHub Actions Scheduling](https://docs.github.com/en/actions/using-workflows/events-that-trigger-workflows#schedule)
- [GitHub CLI Issue Commands](https://cli.github.com/manual/gh_issue_create)

## ✅ Checklist de Setup

- [ ] Crear Projects board "Development Roadmap"
- [ ] Configurar columnas (Backlog, To Review, Planned, In Progress, Done)
- [ ] Habilitar auto-add de issues
- [ ] Crear campos personalizados (Priority, Type, Effort, etc.)
- [ ] Verificar que workflow `daily-changelog.yml` está en `.github/workflows/`
- [ ] Verificar que script `scripts/daily_changelog.py` está disponible
- [ ] Hacer un test manual: `gh workflow run daily-changelog.yml`
- [ ] Verificar que issue se crea automáticamente
- [ ] Verificar que issue aparece en Projects board
- [ ] Configurar notificaciones para nuevas issues

¡Listo! Tu roadmap está automatizado. 🚀
