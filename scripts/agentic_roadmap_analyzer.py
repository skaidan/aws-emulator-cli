#!/usr/bin/env python3
"""
Agentic Roadmap Analyzer

Analiza cambios detectados diariamente y decide automáticamente:
1. ¿Está este cambio ya en el roadmap?
2. ¿Deberíamos adoptarlo?
3. ¿Qué tareas se necesitan?
4. Crea issues automáticas si es necesario
"""

import os
import json
import sys
from datetime import datetime
from pathlib import Path
import subprocess
from dataclasses import dataclass
from typing import Optional


@dataclass
class ChangeItem:
    """Representa un cambio detectado"""
    title: str
    type: str  # 'feature', 'bug', 'docs', 'breaking', 'dependency'
    description: str
    link: str
    impact: str  # 'high', 'medium', 'low'
    

@dataclass
class AnalysisResult:
    """Resultado del análisis agentico"""
    should_adopt: bool
    priority: str  # 'high', 'medium', 'low'
    reasoning: str
    tasks: list[str]
    estimated_effort: str  # 'S', 'M', 'L', 'XL'
    affected_areas: list[str]


class RoadmapAnalyzer:
    """Analiza cambios y toma decisiones sobre adoptarlos"""
    
    def __init__(self):
        self.gh_token = os.getenv("GITHUB_TOKEN")
        self.repo_owner = "skaidan"
        self.repo_name = "aws-emulator-cli"
        self.claude_analysis_enabled = True
        
    def get_roadmap_items(self) -> dict:
        """Obtiene items actuales del roadmap desde GitHub Projects"""
        try:
            # Usar gh CLI para obtener issues/projects
            result = subprocess.run(
                [
                    "gh", "project", "item-list",
                    "Development Roadmap",
                    "--owner", self.repo_owner,
                    "--format", "json"
                ],
                capture_output=True,
                text=True,
                check=False
            )
            
            if result.returncode == 0:
                return json.loads(result.stdout)
            else:
                print(f"⚠️  No se pudo acceder a Projects: {result.stderr}")
                return {}
                
        except Exception as e:
            print(f"⚠️  Error al leer roadmap: {e}")
            return {}
    
    def analyze_with_claude(self, change: ChangeItem, roadmap_context: str) -> AnalysisResult:
        """
        Usa Claude via API para análisis inteligente del cambio.
        
        En un flujo real, esto se conectaría con la API de Copilot/Claude.
        Por ahora, implementamos lógica heurística que se puede mejorar.
        """
        
        # Heurística: Lógica de decisión basada en tipo y contexto
        should_adopt = self._should_adopt_heuristic(change, roadmap_context)
        priority = self._calculate_priority(change)
        affected_areas = self._identify_affected_areas(change)
        tasks = self._generate_tasks(change, affected_areas)
        
        reasoning = self._generate_reasoning(change, should_adopt, priority)
        effort = self._estimate_effort(change, tasks)
        
        return AnalysisResult(
            should_adopt=should_adopt,
            priority=priority,
            reasoning=reasoning,
            tasks=tasks,
            estimated_effort=effort,
            affected_areas=affected_areas
        )
    
    def _should_adopt_heuristic(self, change: ChangeItem, roadmap_context: str) -> bool:
        """
        Decide si deberíamos adoptar este cambio.
        
        Criterios:
        - Breaking changes: Evaluar cuidadosamente (high impact)
        - Security fixes: Siempre adoptar
        - New features: Si se alinean con roadmap
        - Documentation: Generalmente adoptar
        - Dependencies: Si no hay conflictos
        """
        
        # Criterios de decisión automática
        if change.type == "bug" and "security" in change.description.lower():
            return True  # Siempre adoptar fixes de seguridad
        
        if change.type == "breaking":
            return False  # Manual review requerido
        
        if change.type == "docs":
            return True  # Generalmente adoptar
        
        if change.type == "dependency":
            # Solo si es minor/patch update
            return "major" not in change.description.lower()
        
        if change.type == "feature":
            # Evaluar alineación con roadmap
            return self._aligns_with_roadmap(change, roadmap_context)
        
        return True  # Default: adoptar
    
    def _aligns_with_roadmap(self, change: ChangeItem, roadmap_context: str) -> bool:
        """Verifica si el cambio se alinea con roadmap actual"""
        keywords = ["agent", "lambda", "s3", "event", "async", "monitoring"]
        for keyword in keywords:
            if keyword in change.description.lower() and keyword in roadmap_context.lower():
                return True
        return False
    
    def _calculate_priority(self, change: ChangeItem) -> str:
        """Calcula prioridad del cambio"""
        if change.type == "bug" or "security" in change.description.lower():
            return "high"
        if change.type == "breaking":
            return "high"
        if change.type == "feature" and change.impact == "high":
            return "high"
        if change.type == "docs":
            return "low"
        return "medium"
    
    def _identify_affected_areas(self, change: ChangeItem) -> list[str]:
        """Identifica áreas del proyecto afectadas"""
        areas = []
        keywords = {
            "Core": ["core", "main", "infrastructure"],
            "Lambda": ["lambda", "function"],
            "S3": ["s3", "storage", "bucket"],
            "Events": ["event", "eventbridge", "sns", "sqs"],
            "Monitoring": ["logs", "cloudwatch", "metrics"],
            "Documentation": ["docs", "readme", "example"],
            "Testing": ["test", "ci", "coverage"],
        }
        
        desc_lower = (change.description + change.title).lower()
        for area, keywords_list in keywords.items():
            if any(kw in desc_lower for kw in keywords_list):
                areas.append(area)
        
        return areas or ["Core"]
    
    def _generate_tasks(self, change: ChangeItem, affected_areas: list[str]) -> list[str]:
        """
        Genera lista de tareas necesarias para adaptar el proyecto.
        
        Estructura:
        - Review & Assessment
        - Implementation
        - Testing
        - Documentation
        - Integration
        """
        
        tasks = [
            f"🔍 Review cambios de {change.type}: {change.title}",
            f"📋 Evaluar impacto en áreas: {', '.join(affected_areas)}",
        ]
        
        if change.type == "feature":
            tasks.extend([
                f"🔧 Implementar integración de nueva feature",
                f"🧪 Escribir tests para cobertura",
                f"📚 Actualizar documentación",
                f"✅ Validar con awsemu",
            ])
        
        elif change.type == "bug":
            tasks.extend([
                f"🐛 Replicar bug en entorno local",
                f"🔧 Implementar fix",
                f"🧪 Crear test de regresión",
                f"✅ Validar que no rompe nada",
            ])
        
        elif change.type == "dependency":
            tasks.extend([
                f"📦 Actualizar dependencia",
                f"🧪 Verificar compatibilidad",
                f"✅ Correr suite de tests",
                f"🔍 Revisar changelog de dependencia",
            ])
        
        elif change.type == "breaking":
            tasks.extend([
                f"⚠️  Evaluar estrategia de migración",
                f"📚 Escribir migration guide",
                f"🧪 Crear tests de compatibilidad",
                f"🎯 Planear release strategy",
            ])
        
        elif change.type == "docs":
            tasks.extend([
                f"📖 Integrar cambios de documentación",
                f"🔍 Revisar ejemplos",
                f"✅ Validar links y formatos",
            ])
        
        return tasks
    
    def _estimate_effort(self, change: ChangeItem, tasks: list[str]) -> str:
        """Estima effort basado en tipo y número de tareas"""
        task_count = len(tasks)
        
        if change.type == "docs":
            return "S"
        if change.type == "bug" and "security" not in change.description.lower():
            return "S" if task_count <= 3 else "M"
        if change.type == "feature":
            return "L" if task_count > 5 else "M"
        if change.type == "breaking":
            return "XL"
        if change.type == "dependency":
            return "M" if "major" in change.description.lower() else "S"
        
        return "M"
    
    def _generate_reasoning(self, change: ChangeItem, should_adopt: bool, priority: str) -> str:
        """Genera explicación de la decisión"""
        decision = "✅ ADOPTAR" if should_adopt else "⏸️  REVISAR MANUALMENTE"
        
        reasons = {
            "feature": f"{decision} - Nueva feature {priority} prioridad. Evaluar alineación con roadmap.",
            "bug": f"{decision} - Bug fix. {'Crítico - adoptar inmediatamente' if priority == 'high' else 'Revisar en próxima release'}",
            "breaking": f"⏸️  REVISAR MANUALMENTE - Cambio incompatible. Requiere decisión estratégica.",
            "docs": f"{decision} - Mejora de documentación. Generalmente beneficioso.",
            "dependency": f"{decision} - Actualización de dependencia. Verificar compatibilidad.",
        }
        
        return reasons.get(change.type, f"{decision} - Revisar contexto específico.")
    
    def is_in_roadmap(self, change_title: str, roadmap_items: dict) -> bool:
        """Verifica si un cambio ya está en el roadmap"""
        try:
            if not roadmap_items:
                return False
            
            # Búsqueda simple de similitud
            title_lower = change_title.lower()
            for item in roadmap_items.get("items", []):
                item_title = item.get("title", "").lower()
                # Búsqueda de palabras clave
                if any(word in item_title for word in title_lower.split() if len(word) > 3):
                    return True
            return False
        except Exception:
            return False
    
    def create_roadmap_issue(self, change: ChangeItem, analysis: AnalysisResult) -> Optional[str]:
        """
        Crea una issue en GitHub Projects si el cambio debe ser adoptado
        pero no está en el roadmap.
        """
        
        if not analysis.should_adopt:
            print(f"⏸️  No se crea issue: Requiere revisión manual")
            return None
        
        issue_body = self._generate_issue_body(change, analysis)
        
        try:
            # Crear issue en GitHub
            result = subprocess.run(
                [
                    "gh", "issue", "create",
                    "--title", f"[{analysis.priority.upper()}] {change.title}",
                    "--body", issue_body,
                    "--label", f"changelog,{change.type}",
                    "--repo", f"{self.repo_owner}/{self.repo_name}",
                    "--assignee", "@me",  # Asignar al usuario actual
                    "--project", "Development Roadmap",
                ],
                capture_output=True,
                text=True,
                check=False
            )
            
            if result.returncode == 0:
                # Extraer número de issue
                output = result.stdout.strip()
                issue_num = output.split("/")[-1] if "/" in output else "creada"
                print(f"✅ Issue creada: #{issue_num}")
                return issue_num
            else:
                print(f"⚠️  Error creando issue: {result.stderr}")
                return None
                
        except Exception as e:
            print(f"⚠️  Error: {e}")
            return None
    
    def create_subtasks(self, issue_num: str, tasks: list[str]) -> bool:
        """Crea subtasks (como comments con checkboxes)"""
        try:
            if not issue_num or issue_num == "creada":
                return False
            
            checklist = "## 📋 Tareas de Adaptación\n\n"
            for i, task in enumerate(tasks, 1):
                checklist += f"- [ ] {task}\n"
            
            subprocess.run(
                [
                    "gh", "issue", "comment", issue_num,
                    "--body", checklist,
                    "--repo", f"{self.repo_owner}/{self.repo_name}",
                ],
                check=False
            )
            
            print(f"✅ Subtasks añadidas a issue #{issue_num}")
            return True
            
        except Exception as e:
            print(f"⚠️  Error creando subtasks: {e}")
            return False
    
    def _generate_issue_body(self, change: ChangeItem, analysis: AnalysisResult) -> str:
        """Genera body estructurado para la issue"""
        
        body = f"""## 📌 Cambio Detectado

**Tipo:** {change.type.upper()}
**Prioridad:** {analysis.priority.upper()}
**Effort:** {analysis.estimated_effort}
**Áreas Afectadas:** {', '.join(analysis.affected_areas)}

## 📝 Descripción

{change.description}

**Link:** {change.link}

## 🤖 Análisis Agentico

{analysis.reasoning}

### Impacto

- **Cambio original:** {change.title}
- **Tipo de impacto:** {change.impact.upper()}
- **Decisión:** {'✅ ADOPTAR' if analysis.should_adopt else '⏸️ REVISAR'}

## 📊 Desglose de Tareas

"""
        
        for i, task in enumerate(analysis.tasks, 1):
            body += f"{i}. {task}\n"
        
        body += f"""

## 🔗 Referencia

Generado por: Daily Changelog Analyzer (agentico)
Fecha: {datetime.now().isoformat()}
"""
        return body


def main():
    """Entry point del script"""
    
    analyzer = RoadmapAnalyzer()
    
    # Leer changelog issue desde stdin o archivo
    changelog_data = json.loads(sys.stdin.read())
    
    print("=" * 60)
    print("🤖 AGENTIC ROADMAP ANALYZER")
    print("=" * 60)
    
    # Obtener roadmap actual
    print("\n📋 Leyendo roadmap actual...")
    roadmap = analyzer.get_roadmap_items()
    roadmap_context = json.dumps(roadmap, indent=2)
    
    # Procesar cada cambio
    changes = changelog_data.get("changes", [])
    adopted_count = 0
    reviewed_count = 0
    
    for change_data in changes:
        change = ChangeItem(**change_data)
        
        print(f"\n{'─' * 60}")
        print(f"🔍 Analizando: {change.title}")
        print(f"   Tipo: {change.type} | Impacto: {change.impact}")
        
        # Verificar si ya está en roadmap
        in_roadmap = analyzer.is_in_roadmap(change.title, roadmap)
        if in_roadmap:
            print(f"   ℹ️  Ya está en roadmap - Skipping")
            continue
        
        # Análisis agentico
        analysis = analyzer.analyze_with_claude(change, roadmap_context)
        
        print(f"   Decisión: {analysis.reasoning}")
        print(f"   Prioridad: {analysis.priority}")
        print(f"   Effort: {analysis.estimated_effort}")
        print(f"   Áreas: {', '.join(analysis.affected_areas)}")
        
        # Crear issue si se debe adoptar
        if analysis.should_adopt:
            issue_num = analyzer.create_roadmap_issue(change, analysis)
            if issue_num:
                analyzer.create_subtasks(issue_num, analysis.tasks)
                adopted_count += 1
        else:
            reviewed_count += 1
    
    # Resumen
    print(f"\n{'=' * 60}")
    print(f"📊 RESUMEN")
    print(f"{'=' * 60}")
    print(f"✅ Adoptadas/Creadas: {adopted_count} issues")
    print(f"⏸️  Requieren revisión manual: {reviewed_count}")
    print(f"ℹ️  Ya en roadmap: {len(changes) - adopted_count - reviewed_count}")
    print(f"\n✨ Análisis completado - Roadmap actualizado")


if __name__ == "__main__":
    main()
