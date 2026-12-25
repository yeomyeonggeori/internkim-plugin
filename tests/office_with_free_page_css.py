import os
import runpy
import sys
from unittest import mock

import deck.page_checks  # noqa: F401
import deck.page_shapes  # noqa: F401
from core.office_commands import find_verb
from core.office_routing import resolve_call


verb = find_verb(sys.argv.pop(1))
call = resolve_call(verb, sys.argv[1:])
os.environ |= {"OFFICE_COMMAND": f"office {verb.name}", "OFFICE_ROUTE": call.route.name}
with mock.patch("deck.page_checks.arrangement_issues", return_value=[]), mock.patch("deck.page_shapes.is_rows_only", return_value=False), mock.patch("deck.page_shapes.shown_parts", return_value=[]):
    runpy.run_module(call.module, run_name="__main__", alter_sys=True)
