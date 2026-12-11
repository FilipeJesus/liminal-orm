import random

import pytest

from liminal.base.codegen import deterministic_repr, render_imports
from liminal.enums import BenchlingEntityType, BenchlingNamingStrategy
from liminal.orm.schema_properties import SchemaProperties

ENTITY_SCHEMA_IMPORTS = [
    "from sqlalchemy import Column as SqlColumn",
    "from liminal.orm.column import Column",
    "from liminal.orm.base_model import BaseModel",
    "from liminal.orm.schema_properties import SchemaProperties",
    "from liminal.orm.mixins import CustomEntityMixin",
    "from liminal.enums import BenchlingEntityType, BenchlingFieldType",
    "from datetime import datetime",
    "from liminal.orm.relationship import single_relationship",
    "from liminal.orm.relationship import multi_relationship",
    "from ...dropdowns import SampleType, Antibody, SampleType",
    "from liminal.orm.name_template import NameTemplate",
    "from liminal.orm import thing",
]

EXPECTED = """from datetime import datetime

from liminal.enums import BenchlingEntityType, BenchlingFieldType
from liminal.orm import thing
from liminal.orm.base_model import BaseModel
from liminal.orm.column import Column
from liminal.orm.mixins import CustomEntityMixin
from liminal.orm.name_template import NameTemplate
from liminal.orm.relationship import multi_relationship, single_relationship
from liminal.orm.schema_properties import SchemaProperties
from sqlalchemy import Column as SqlColumn

from ...dropdowns import Antibody, SampleType"""


class TestRenderImports:
    def test_groups_sorts_and_merges(self) -> None:
        assert render_imports(ENTITY_SCHEMA_IMPORTS) == EXPECTED

    def test_order_of_input_does_not_matter(self) -> None:
        rng = random.Random(0)
        for _ in range(20):
            shuffled = ENTITY_SCHEMA_IMPORTS[:]
            rng.shuffle(shuffled)
            assert render_imports(shuffled) == EXPECTED

    def test_parent_module_before_children(self) -> None:
        rendered = render_imports(
            [
                "from liminal.orm_extras import a",
                "from liminal.orm.column import b",
                "from liminal.orm import c",
            ]
        )
        assert rendered.splitlines() == [
            "from liminal.orm import c",
            "from liminal.orm.column import b",
            "from liminal.orm_extras import a",
        ]

    def test_names_ordered_by_type(self) -> None:
        rendered = render_imports(["from x import helper, Model, CONSTANT, Another"])
        assert rendered == "from x import CONSTANT, Another, Model, helper"

    def test_plain_imports_before_from_imports_in_section(self) -> None:
        rendered = render_imports(
            ["from json import loads", "import re", "import json"]
        )
        assert rendered.splitlines() == [
            "import json",
            "import re",
            "from json import loads",
        ]

    def test_relative_imports_furthest_first(self) -> None:
        rendered = render_imports(
            ["from .a import A", "from ...c import C", "from ..b import B"]
        )
        assert rendered.splitlines() == [
            "from ...c import C",
            "from ..b import B",
            "from .a import A",
        ]

    def test_rejects_non_import(self) -> None:
        with pytest.raises(ValueError):
            render_imports(["x = 1"])


class TestDeterministicRepr:
    def test_sets_are_sorted(self) -> None:
        assert deterministic_repr({"b", "a", "c"}) == "{'a', 'b', 'c'}"
        assert deterministic_repr(set()) == "set()"
        assert deterministic_repr(frozenset({2, 1})) == "frozenset({1, 2})"

    def test_nested_and_plain_values(self) -> None:
        assert (
            deterministic_repr({"k": {"z", "y"}, "n": [1, None]})
            == "{'k': {'y', 'z'}, 'n': [1, None]}"
        )
        assert deterministic_repr("x") == "'x'"

    def test_schema_properties_repr_is_sorted_and_executable(self) -> None:
        props = SchemaProperties(
            name="Cell",
            warehouse_name="cell",
            prefix="CELL",
            entity_type=BenchlingEntityType.CUSTOM_ENTITY,
            naming_strategies={
                BenchlingNamingStrategy.REPLACE_NAMES_WITH_TEMPLATE,
                BenchlingNamingStrategy.IDS_FROM_NAMES,
            },
            constraint_fields={"tag_id", "in_vivo_group"},
        )
        rendered = repr(props)
        assert (
            "naming_strategies={BenchlingNamingStrategy.IDS_FROM_NAMES, BenchlingNamingStrategy.REPLACE_NAMES_WITH_TEMPLATE}"
            in rendered
        )
        assert "constraint_fields={'in_vivo_group', 'tag_id'}" in rendered
        assert eval(rendered) == props  # noqa: S307
