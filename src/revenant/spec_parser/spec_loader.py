"""Build a `Spec` for every spec folder in a project.

All file access goes through `project.py`; this module only combines the parsers.
"""

from pathlib import Path

from revenant.models import ScanError, Spec
from revenant.project import SPECS_FOLDER, discover_specs, read_optional_spec_file, read_spec_file
from revenant.runtime import implements
from revenant.spec_parser.design_parser import parse_design
from revenant.spec_parser.requirements_parser import parse_requirements, requirement_ids


@implements("drift-detector-core/REQ-1.1", "drift-detector-core/REQ-1.6", "drift-detector-core/REQ-2.8")
def load_specs(project_root: Path) -> tuple[list[Spec], list[ScanError]]:
    """Load every spec in sorted order, with all errors from discovery, reading and parsing.

    `design.md` is optional. If `requirements.md` cannot be read, `design.md` is not parsed,
    since every ID it names would otherwise be reported as undefined.
    """
    names = discover_specs(project_root)
    if isinstance(names, ScanError):
        return [], [names]
    specs: list[Spec] = []
    errors: list[ScanError] = []
    for name in names:
        folder = f"{SPECS_FOLDER}/{name}"
        requirements_source = read_spec_file(project_root, f"{folder}/requirements.md")
        if isinstance(requirements_source, ScanError):
            errors.append(requirements_source)
            specs.append(Spec(name=name))
            continue
        requirements, requirement_errors = parse_requirements(requirements_source.text, requirements_source.path)
        errors.extend(requirement_errors)
        interfaces = []
        design_source = read_optional_spec_file(project_root, f"{folder}/design.md")
        if isinstance(design_source, ScanError):
            errors.append(design_source)
        elif design_source is not None:
            interfaces, design_errors = parse_design(design_source.text, design_source.path, name, requirement_ids(requirements))
            errors.extend(design_errors)
        specs.append(Spec(name=name, requirements=tuple(requirements), interfaces=tuple(interfaces)))
    return specs, errors
