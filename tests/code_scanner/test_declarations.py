import ast
import keyword
import textwrap
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.declarations import extract_class, extract_signature, parse_python
from revenant.models import ClassShape, FunctionSignature, ModelKind, Parameter, ParameterKind
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

DECLARATIONS_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "code_scanner" / "declarations.py"

POSITIONAL_ONLY = ParameterKind.POSITIONAL_ONLY
POSITIONAL_OR_KEYWORD = ParameterKind.POSITIONAL_OR_KEYWORD
VAR_POSITIONAL = ParameterKind.VAR_POSITIONAL
KEYWORD_ONLY = ParameterKind.KEYWORD_ONLY
VAR_KEYWORD = ParameterKind.VAR_KEYWORD


def first_definition(source: str) -> ast.stmt:
    return ast.parse(textwrap.dedent(source)).body[0]


def signature(source: str) -> FunctionSignature:
    node = first_definition(source)
    assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    return extract_signature(node)


def class_shape(source: str) -> ClassShape:
    node = first_definition(source)
    assert isinstance(node, ast.ClassDef)
    return extract_class(node)


def parameters(source: str) -> list[tuple[str, ParameterKind, str | None, str | None]]:
    return [(parameter.name, parameter.kind, parameter.annotation, parameter.default) for parameter in signature(source).parameters]


# Parameter kinds and order (4.4)


def test_all_five_parameter_kinds_in_source_order() -> None:
    assert parameters("def f(a, b, /, c, d, *args, e, f, **kwargs): ...") == [
        ("a", POSITIONAL_ONLY, None, None),
        ("b", POSITIONAL_ONLY, None, None),
        ("c", POSITIONAL_OR_KEYWORD, None, None),
        ("d", POSITIONAL_OR_KEYWORD, None, None),
        ("args", VAR_POSITIONAL, None, None),
        ("e", KEYWORD_ONLY, None, None),
        ("f", KEYWORD_ONLY, None, None),
        ("kwargs", VAR_KEYWORD, None, None),
    ]


def test_a_bare_star_adds_no_parameter() -> None:
    assert parameters("def f(a, *, b): ...") == [("a", POSITIONAL_OR_KEYWORD, None, None), ("b", KEYWORD_ONLY, None, None)]


def test_a_function_without_parameters() -> None:
    assert signature("def f(): ...") == FunctionSignature(name="f")


@pytest.mark.parametrize(
    "source, expected",
    [
        ("def f(*args): ...", [("args", VAR_POSITIONAL)]),
        ("def f(**kwargs): ...", [("kwargs", VAR_KEYWORD)]),
        ("def f(a, /): ...", [("a", POSITIONAL_ONLY)]),
        ("def f(*, a): ...", [("a", KEYWORD_ONLY)]),
        ("def f(*args, **kwargs): ...", [("args", VAR_POSITIONAL), ("kwargs", VAR_KEYWORD)]),
    ],
)
def test_single_kind_signatures(source: str, expected: list[tuple[str, ParameterKind]]) -> None:
    assert [(name, kind) for name, kind, _, _ in parameters(source)] == expected


# Defaults line up with their parameters


def test_positional_defaults_align_with_the_last_positional_parameters_across_the_slash() -> None:
    assert parameters("def f(a, b=1, /, c=2, d=3): ...") == [
        ("a", POSITIONAL_ONLY, None, None),
        ("b", POSITIONAL_ONLY, None, "1"),
        ("c", POSITIONAL_OR_KEYWORD, None, "2"),
        ("d", POSITIONAL_OR_KEYWORD, None, "3"),
    ]


def test_defaults_only_on_positional_only_parameters() -> None:
    assert parameters("def f(a=1, b=2, /): ...") == [("a", POSITIONAL_ONLY, None, "1"), ("b", POSITIONAL_ONLY, None, "2")]


def test_keyword_only_defaults_may_have_gaps() -> None:
    assert parameters("def f(*, a, b=1, c, d=None): ...") == [
        ("a", KEYWORD_ONLY, None, None),
        ("b", KEYWORD_ONLY, None, "1"),
        ("c", KEYWORD_ONLY, None, None),
        ("d", KEYWORD_ONLY, None, "None"),
    ]


def test_positional_and_keyword_only_defaults_together() -> None:
    assert parameters("def f(a, b=10, *args, c=20, d, **kwargs): ...") == [
        ("a", POSITIONAL_OR_KEYWORD, None, None),
        ("b", POSITIONAL_OR_KEYWORD, None, "10"),
        ("args", VAR_POSITIONAL, None, None),
        ("c", KEYWORD_ONLY, None, "20"),
        ("d", KEYWORD_ONLY, None, None),
        ("kwargs", VAR_KEYWORD, None, None),
    ]


@pytest.mark.parametrize(
    "written, canonical",
    [
        ('"a"', "'a'"),
        ("1_000", "1000"),
        ("( 1 , 2 )", "(1, 2)"),
        ("-1", "-1"),
        ("DEFAULT_COUNT", "DEFAULT_COUNT"),
        ("Field( default = 1 )", "Field(default=1)"),
        ("lambda: []", "lambda: []"),
        ("Optional[int]", "Optional[int]"),
    ],
)
def test_defaults_are_stored_as_canonical_default_text(written: str, canonical: str) -> None:
    assert parameters(f"def f(x={written}): ...") == [("x", POSITIONAL_OR_KEYWORD, None, canonical)]


# Annotations are canonical (6.2)


def test_annotations_on_every_kind_and_the_return_are_canonical() -> None:
    extracted = signature("def f(a: Optional[int], /, b: List[str] = [], *args: 'Candy', c: typing.Dict[str, int], **kwargs: Union[int, str]) -> Optional[List[int]]: ...")

    assert [(parameter.name, parameter.annotation) for parameter in extracted.parameters] == [
        ("a", "int | None"),
        ("b", "list[str]"),
        ("args", "'Candy'"),
        ("c", "dict[str, int]"),
        ("kwargs", "int | str"),
    ]
    assert extracted.parameters[1].default == "[]"
    assert extracted.return_annotation == "list[int] | None"


def test_missing_annotations_are_none() -> None:
    extracted = signature("def f(a, *args, **kwargs): ...")

    assert all(parameter.annotation is None for parameter in extracted.parameters)
    assert extracted.return_annotation is None


# async, decorators, body


def test_async_is_recorded() -> None:
    assert signature("async def fetch(limit: int = 10) -> list[str]: ...") == FunctionSignature(
        name="fetch",
        parameters=(Parameter(name="limit", kind=POSITIONAL_OR_KEYWORD, annotation="int", default="10"),),
        return_annotation="list[str]",
        is_async=True,
    )
    assert signature("def fetch(): ...").is_async is False


def test_decorators_docstring_and_body_are_not_read() -> None:
    plain = signature("def add_candy(name: str, count: int = 1) -> str: ...")
    decorated = signature(
        '''
        @app.post("/candies")
        @implements("candy-ledger/REQ-2.1")
        def add_candy(name: str, count: int = 1) -> str:
            """Add candy to the ledger."""
            total = count * 2
            return f"{name}:{total}"
        '''
    )

    assert decorated == plain


def test_unicode_names_are_kept() -> None:
    assert parameters("def caf\u00e9(na\u00efve: str = 'cr\u00e8me'): ...") == [("na\u00efve", POSITIONAL_OR_KEYWORD, "str", "'cr\u00e8me'")]
    assert signature("def caf\u00e9(): ...").name == "caf\u00e9"


def test_type_comments_are_ignored() -> None:
    assert parameters("def f(a, b):  # type: (int, str) -> None\n    pass\n") == [("a", POSITIONAL_OR_KEYWORD, None, None), ("b", POSITIONAL_OR_KEYWORD, None, None)]


def test_extraction_does_not_change_the_node() -> None:
    node = first_definition("def f(a: Optional[int] = None, *, b: List[str]) -> typing.Dict[str, int]: ...")
    before = ast.dump(node, include_attributes=True)

    extract_signature(node)  # type: ignore[arg-type]

    assert ast.dump(node, include_attributes=True) == before


# Classes and methods


def test_methods_keep_self_and_cls_and_are_listed_in_source_order() -> None:
    shape = class_shape(
        """
        class CandyLedger:
            def __init__(self, owner: str) -> None: ...

            @staticmethod
            def unit() -> str: ...

            @classmethod
            def empty(cls) -> "CandyLedger": ...

            async def add(self, name: str, count: int = 1) -> int: ...
        """
    )

    assert shape.name == "CandyLedger"
    assert shape.data_model is None
    assert [method.name for method in shape.methods] == ["__init__", "unit", "empty", "add"]
    assert [parameter.name for parameter in shape.methods[0].parameters] == ["self", "owner"]
    assert shape.methods[1].parameters == ()
    assert [parameter.name for parameter in shape.methods[2].parameters] == ["cls"]
    assert shape.methods[2].return_annotation == "'CandyLedger'"
    assert shape.methods[3].is_async is True


def test_only_functions_directly_in_the_class_body_are_methods() -> None:
    shape = class_shape(
        """
        class Ledger:
            limit: int = 10
            label = "candy"

            def total(self) -> int:
                def helper() -> int:
                    return 1
                return helper()

            class Entry:
                def inner(self) -> None: ...

            if True:
                def conditional(self) -> None: ...

            lambda_method = lambda self: 1
        """
    )

    assert [method.name for method in shape.methods] == ["total"]


def test_a_name_defined_twice_appears_twice() -> None:
    shape = class_shape(
        """
        class Candy:
            @property
            def count(self) -> int: ...

            @count.setter
            def count(self, value: int) -> None: ...
        """
    )

    assert [(method.name, len(method.parameters)) for method in shape.methods] == [("count", 1), ("count", 2)]


def test_an_empty_class_has_no_methods() -> None:
    assert class_shape("class Marker: ...") == ClassShape(name="Marker")
    assert class_shape('class Marker:\n    """Only a docstring."""\n') == ClassShape(name="Marker")


def test_bases_and_decorators_do_not_change_a_plain_class_shape() -> None:
    assert class_shape("@register\nclass Ledger(Base, metaclass=Meta):\n    def total(self) -> int: ...\n") == class_shape(
        "class Ledger:\n    def total(self) -> int: ...\n"
    )


# parse_python (4.3)


def test_parse_python_returns_a_module() -> None:
    module = parse_python("def f(): ...\nclass C: ...\n")

    assert isinstance(module, ast.Module)
    assert [type(node).__name__ for node in module.body] == ["FunctionDef", "ClassDef"]


@pytest.mark.parametrize("source", ['pattern = "\\d+"\n', "assert (1, 'x')\n", "x = 1 is 1\n"])
def test_parse_python_suppresses_warnings_about_the_scanned_code(source: str) -> None:
    # pytest turns warnings into errors here, so this fails if any warning escapes.
    assert isinstance(parse_python(source), ast.Module)


def test_parse_python_does_not_change_the_callers_warning_filters() -> None:
    import warnings

    before = list(warnings.filters)

    parse_python('pattern = "\\d+"\n')

    assert warnings.filters == before


@pytest.mark.parametrize("source", ["def f(:\n", "x = 1\x00\n", "y = 'a\x00'\n"], ids=["syntax-error", "null-character", "null-in-string"])
def test_parse_python_raises_syntax_error_for_invalid_source(source: str) -> None:
    with pytest.raises(SyntaxError):
        parse_python(source)


@pytest.mark.parametrize("source, line", [("x = 1\x00\n", 1), ("x = 1\ny = 2\x00\n", 2), ("a\nb\nc\x00\nd\x00\n", 3)])
def test_a_null_character_is_reported_at_the_line_of_the_first_one(source: str, line: int) -> None:
    with pytest.raises(SyntaxError, match="null characters") as raised:
        parse_python(source)

    assert raised.value.lineno == line


def test_parse_python_never_runs_the_code() -> None:
    module = parse_python("import os\nos.remove('anything')\nraise SystemExit(1)\n")

    assert len(module.body) == 3


# Design conformance and tags


@pytest.mark.parametrize("name", ["extract_signature", "extract_class", "parse_python"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(
        node for node in ast.parse(DECLARATIONS_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name
    )
    function = {"extract_signature": extract_signature, "extract_class": extract_class, "parse_python": parse_python}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Property tests: random valid `def` sources, built from parts with known canonical text.

ANNOTATIONS = [
    ("int", "int"),
    ("Optional[int]", "int | None"),
    ("typing.List[str]", "list[str]"),
    ("dict[str, int]", "dict[str, int]"),
    ("Union[int, str]", "int | str"),
    ('"Candy"', "'Candy'"),
    ("Candy | None", "Candy | None"),
    ("Callable[[int], str]", "Callable[[int], str]"),
]
DEFAULTS = [
    ("1", "1"),
    ("1_000", "1000"),
    ('"a"', "'a'"),
    ("None", "None"),
    ("( 1 , 2 )", "(1, 2)"),
    ("[]", "[]"),
    ("-1", "-1"),
    ("DEFAULT", "DEFAULT"),
    ("Field(default = 1)", "Field(default=1)"),
]
DECORATORS = ["@staticmethod", "@app.get('/candies')", "@implements('REQ-1.2')", "@functools.cache", "@property"]
BODIES = ["pass", "...", '"""Doc."""\n    return 1', "x = 1\n    return x"]

identifiers = st.from_regex(r"[a-z_][a-z0-9_]{0,8}", fullmatch=True).filter(lambda name: not keyword.iskeyword(name))
optional_annotations = st.none() | st.sampled_from(ANNOTATIONS)
defaults = st.sampled_from(DEFAULTS)


def parameter_text(name: str, annotation: tuple[str, str] | None, default: tuple[str, str] | None, spacing: str) -> str:
    text = name if annotation is None else f"{name}:{spacing}{annotation[0]}"
    if default is not None:
        text += f"{spacing}={spacing}{default[0]}" if annotation is not None else f"={default[0]}"
    return text


@st.composite
def function_sources(draw: st.DrawFn) -> tuple[str, FunctionSignature]:
    """A random valid `def` and the signature it must extract to."""
    names = draw(st.lists(identifiers, unique=True, max_size=8))
    counts = sorted(draw(st.lists(st.integers(min_value=0, max_value=len(names)), min_size=2, max_size=2)))
    positional_only, positional_or_keyword = names[: counts[0]], names[counts[0] : counts[1]]
    rest = names[counts[1] :]
    var_positional = rest.pop(0) if rest and draw(st.booleans()) else None
    var_keyword = rest.pop() if rest and draw(st.booleans()) else None
    keyword_only = rest
    spacing = draw(st.sampled_from(["", " "]))

    texts: list[str] = []
    expected: list[Parameter] = []

    def add(name: str, kind: ParameterKind, default: tuple[str, str] | None, prefix: str = "") -> None:
        annotation = draw(optional_annotations)
        texts.append(prefix + parameter_text(name, annotation, default, spacing))
        expected.append(Parameter(name=name, kind=kind, annotation=None if annotation is None else annotation[1], default=None if default is None else default[1]))

    positional = positional_only + positional_or_keyword
    first_default = draw(st.integers(min_value=0, max_value=len(positional)))
    for index, name in enumerate(positional):
        kind = POSITIONAL_ONLY if index < len(positional_only) else POSITIONAL_OR_KEYWORD
        add(name, kind, draw(defaults) if index >= first_default else None)
        if index == len(positional_only) - 1:
            texts.append("/")
    if var_positional is not None:
        add(var_positional, VAR_POSITIONAL, None, prefix="*")
    elif keyword_only:
        texts.append("*")
    for name in keyword_only:
        add(name, KEYWORD_ONLY, draw(st.none() | defaults))
    if var_keyword is not None:
        add(var_keyword, VAR_KEYWORD, None, prefix="**")

    function_name = draw(identifiers)
    is_async = draw(st.booleans())
    returns = draw(optional_annotations)
    decorators = draw(st.lists(st.sampled_from(DECORATORS), max_size=2))
    header = f"{'async ' if is_async else ''}def {function_name}({(',' + spacing).join(texts)})"
    if returns is not None:
        header += f"{spacing}->{spacing}{returns[0]}"
    source = "".join(f"{decorator}\n" for decorator in decorators) + f"{header}:\n    {draw(st.sampled_from(BODIES))}\n"
    return source, FunctionSignature(
        name=function_name,
        parameters=tuple(expected),
        return_annotation=None if returns is None else returns[1],
        is_async=is_async,
    )


@settings(deadline=None)
@given(function_sources())
def test_generated_functions_extract_to_exactly_their_signature(generated: tuple[str, FunctionSignature]) -> None:
    source, expected = generated

    assert signature(source) == expected


@settings(deadline=None)
@given(name=identifiers, methods=st.lists(function_sources(), max_size=4), noise=st.lists(st.sampled_from(["x: int = 1", "label = 'a'", "class Inner:\n    def hidden(self): ...", "if True:\n    def conditional(self): ..."]), max_size=3))
def test_generated_classes_list_exactly_their_direct_methods(name: str, methods: list[tuple[str, FunctionSignature]], noise: list[str]) -> None:
    members = [method_source for method_source, _ in methods] + noise
    body = "\n".join(textwrap.indent(member, "    ") for member in members) or "    pass"

    shape = class_shape(f"class {name}:\n{body}\n")

    assert shape == ClassShape(name=name, methods=tuple(expected for _, expected in methods))


# Model fields (2.5, 4.5, 7.1, 7.2)


def fields_of(source: str):  # type: ignore[no-untyped-def]
    shape = class_shape(source)
    assert shape.data_model is not None
    return shape.data_model.fields


@pytest.mark.parametrize(
    ("value", "required", "default", "factory"),
    [
        ("", True, None, None),
        (" = Field()", True, None, None),
        (" = Field(...)", True, None, None),
        (" = Field(default=...)", True, None, None),
        (" = Field(1)", False, "1", None),
        (" = Field(default=1)", False, "1", None),
        (" = field(default=2)", False, "2", None),
        (" = Field(None)", False, "None", None),
        (" = Field(default_factory=list)", False, None, "list"),
        (" = field(default_factory=dict)", False, None, "dict"),
        (" = 3", False, "3", None),
        (" = (1, 2)", False, "(1, 2)", None),
        (" = None", False, "None", None),
    ],
    ids=[
        "no-value",
        "Field-empty",
        "Field-ellipsis",
        "Field-default-ellipsis",
        "Field-positional",
        "Field-default-keyword",
        "field-default-keyword",
        "Field-None",
        "Field-factory",
        "field-factory",
        "plain-value",
        "tuple-value",
        "None-value",
    ],
)
def test_field_defaults_follow_the_design_table(value: str, required: bool, default: str | None, factory: str | None) -> None:
    fields = fields_of(f"class Candy(BaseModel):\n    count: int{value}\n")

    assert [(field.required, field.default, field.default_factory) for field in fields] == [(required, default, factory)]


@pytest.mark.parametrize("header", ["class Candy(BaseModel):", "class Candy(pydantic.BaseModel):", "class Candy(BaseModel, frozen=True):"])
def test_pydantic_models_are_recognised_by_their_base(header: str) -> None:
    data_model = class_shape(f"{header}\n    count: int = 1\n").data_model

    assert data_model is not None and data_model.kind is ModelKind.PYDANTIC


@pytest.mark.parametrize("decorator", ["@dataclass", "@dataclasses.dataclass", "@dataclass(frozen=True)", "@dataclasses.dataclass(slots=True)"])
def test_dataclasses_are_recognised_by_their_decorator(decorator: str) -> None:
    data_model = class_shape(f"{decorator}\nclass Candy:\n    count: int = 1\n").data_model

    assert data_model is not None and data_model.kind is ModelKind.DATACLASS


def test_plain_classes_and_lookalike_bases_have_no_data_model() -> None:
    for source in [
        "class Candy:\n    count: int = 1\n",
        "class Candy(Base):\n    count: int = 1\n",
        "class Candy(MyBaseModel):\n    count: int = 1\n",
        "@register\nclass Candy:\n    count: int = 1\n",
    ]:
        assert class_shape(source).data_model is None


def test_class_variables_private_names_and_model_config_are_not_fields() -> None:
    fields = fields_of(
        "class Candy(BaseModel):\n"
        "    model_config = ConfigDict(frozen=True)\n"
        "    model_config: ConfigDict = ConfigDict(frozen=True)\n"
        "    _cache: int = 0\n"
        "    LIMIT: ClassVar[int] = 10\n"
        "    LABEL: typing.ClassVar[str] = 'x'\n"
        "    count: int = 1\n"
        "    unannotated = 5\n"
    )

    assert [field.name for field in fields] == ["count"]


def test_fields_keep_their_order_and_use_canonical_annotations() -> None:
    fields = fields_of("class Candy(BaseModel):\n    tags: Optional[List[str]] = None\n    name: str\n    count: int = 1\n")

    assert [(field.name, field.annotation) for field in fields] == [("tags", "list[str] | None"), ("name", "str"), ("count", "int")]


def test_only_fields_written_in_the_class_body_are_read() -> None:
    module = ast.parse("class Base(BaseModel):\n    a: int\n\nclass Child(BaseModel):\n    b: int = 2\n")
    child = module.body[1]
    assert isinstance(child, ast.ClassDef)

    data_model = extract_class(child).data_model

    assert data_model is not None
    assert [field.name for field in data_model.fields] == ["b"]


def test_a_subclass_that_names_no_model_base_is_not_a_model() -> None:
    # Design rule: a class is a model when a base is BaseModel, or a dataclass decorator is
    # present. A class that only inherits from another model in the file is not recognised.
    module = ast.parse("class Base(BaseModel):\n    a: int\n\nclass Child(Base):\n    b: int = 2\n")
    child = module.body[1]
    assert isinstance(child, ast.ClassDef)

    assert extract_class(child).data_model is None


def test_a_model_keeps_its_methods() -> None:
    shape = class_shape("class Candy(BaseModel):\n    count: int = 1\n    def total(self) -> int: ...\n")

    assert [method.name for method in shape.methods] == ["total"]
    assert shape.data_model is not None and [field.name for field in shape.data_model.fields] == ["count"]


def test_dataclass_fields_with_field_calls_follow_the_same_rules() -> None:
    fields = fields_of("@dataclass\nclass Candy:\n    tags: list[str] = field(default_factory=list)\n    count: int = field(default=1)\n    name: str = field()\n")

    assert [(field.name, field.required, field.default, field.default_factory) for field in fields] == [
        ("tags", False, None, "list"),
        ("count", False, "1", None),
        ("name", True, None, None),
    ]
