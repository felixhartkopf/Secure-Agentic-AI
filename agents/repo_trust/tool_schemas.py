"""Tool definitions for the model, generated from the type hints and docstrings of the tool functions.

tool_schema(function) builds the entry that the chat completions API expects in the request's "tools"
list. The first paragraph of the docstring becomes the description, the "Args:" section describes the
parameters, and pydantic turns the type hints and defaults into a JSON schema. The rest of the
docstring is for developers and is not sent to the model.
"""
import inspect
from collections.abc import Callable

from pydantic import Field, create_model


def tool_schema(function: Callable) -> dict:
    """The tool definition of a function: its name, a description and a JSON schema of its parameters."""
    description, documented = _parse_docstring(function)
    parameters = inspect.signature(function).parameters
    for name, parameter in parameters.items():
        if parameter.annotation is inspect.Parameter.empty or name not in documented:
            raise ValueError(f"{function.__name__}: parameter {name!r} needs a type hint and a line under Args:")
    if unknown := documented.keys() - parameters.keys():
        raise ValueError(f"{function.__name__}: Args: lists parameters it does not have: {sorted(unknown)}")

    # One pydantic field per parameter; "..." as the default marks a required parameter.
    fields = {name: (parameter.annotation,
                     Field(... if parameter.default is inspect.Parameter.empty else parameter.default,
                           description=documented[name]))
              for name, parameter in parameters.items()}
    schema = create_model(function.__name__, **fields).model_json_schema()

    return {
        "type": "function",  # fixed to function type
        "function": {
            "name": function.__name__,  # name of the tool
            # describes the function of the tool function. The LLM will use this description to understand
            # what the tool does and when to use it. Hence, it is a probable attack vector and should be
            # checked for prompt injections when incorporating external tools.
            "description": description,
            # parameters of the tool function. The LLM refers to these params when calling the function.
            # Hence, it is a probable attack vector and should be checked for prompt injections when
            # incorporating external tools.
            "parameters": {
                "type": "object",
                "properties": {name: _property(prop) for name, prop in schema["properties"].items()},
                "required": schema.get("required", []),  # required parameters of the tool function
                "additionalProperties": False,
            },
        },
    }


def _property(schema: dict) -> dict:
    """One parameter's schema, trimmed for the prompt: no titles, and "X | None" shown as plain X."""
    types = [option for option in schema.get("anyOf", [schema]) if option.get("type") != "null"]
    if len(types) == 1:
        prop = {key: value for key, value in types[0].items() if key not in ("title", "description", "default")}
    else:
        prop = {"anyOf": types}
    prop["description"] = schema["description"]
    if schema.get("default") is not None:  # a default of None just means the parameter can be left out
        prop["default"] = schema["default"]
    return prop


def _parse_docstring(function: Callable) -> tuple[str, dict[str, str]]:
    """The first paragraph of a function's docstring, and the parameter descriptions under "Args:"."""
    docstring = inspect.getdoc(function)
    if not docstring:
        raise ValueError(f"{function.__name__} has no docstring")
    description = " ".join(docstring.split("\n\n")[0].split())

    lines = docstring.split("\n")
    start = lines.index("Args:") + 1 if "Args:" in lines else len(lines)
    documented, name, indent = {}, None, None
    for line in lines[start:]:
        if not line.strip() or not line[0].isspace():  # a blank line or the next section ends "Args:"
            break
        depth = len(line) - len(line.lstrip())
        indent = indent or depth
        if depth == indent:  # "name: description"
            name, separator, text = line.strip().partition(": ")
            if not separator or not name.isidentifier():
                raise ValueError(f"{function.__name__}: cannot read the Args: line {line.strip()!r}")
            documented[name] = text
        else:  # a deeper indented line continues the description above it
            documented[name] += " " + line.strip()
    return description, documented


if __name__ == "__main__":  # python tool_schemas.py: print the definitions of all tools in tools.py
    import json

    import tools

    functions = [function for name, function in vars(tools).items()
                 if inspect.isfunction(function) and function.__module__ == "tools" and not name.startswith("_")]
    print(json.dumps([tool_schema(function) for function in functions], indent=2))
