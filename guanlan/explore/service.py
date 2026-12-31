"""Single validated request contract shared by CLI, MCP and local HTTP."""

from __future__ import annotations

from typing import Any, Callable

DESCRIPTIONS = {
    "open": "Read a public HTML, text or PDF URL, or a local ref_id. Returns numbered lines and immutable link IDs.",
    "find": "Search every line of a document snapshot for a literal string. Returns matching lines, context and PDF pages.",
    "click": "Open a numbered public link from a previous snapshot. Supply target=ref_id and id from links.",
    "literature": "Find papers in arXiv, Crossref and Europe PMC. Returns metadata, DOI and PDF links. Optional full_text finds a phrase in up to three public PDFs.",
    "images": "Find public images by keyword or from a URL/ref_id. Check source and license before reuse.",
    "screenshot": "Render a single PDF page as PNG (base64). Page numbers start at one.",
}
_OUTPUT = {
    "open": ("ref_id", "lines", "links"),
    "find": ("ref_id", "match_count", "matches"),
    "click": ("ref_id", "parent_ref", "link_id"),
    "literature": ("results", "sources"),
    "images": ("results",),
    "screenshot": ("ref_id", "page", "png_base64"),
}
OUTPUT_FIELDS = {"guanlan_" + name: fields for name, fields in _OUTPUT.items()}
_ARGUMENTS = {
    "open": ("target", "lineno", "limit", "link_offset"),
    "find": ("target", "pattern", "limit", "offset", "context"),
    "click": ("target", "id", "limit"),
    "literature": ("query", "source", "limit", "full_text"),
    "images": ("query", "target", "limit"),
    "screenshot": ("target", "page"),
}
_REQUIRED = {
    "open": ["target"],
    "find": ["target", "pattern"],
    "click": ["target", "id"],
    "literature": ["query"],
    "images": [],
    "screenshot": ["target"],
}
_TYPES: dict[str, dict[str, Any]] = {
    "query": {"type": "string", "maxLength": 500},
    "target": {
        "type": "string",
        "maxLength": 4096,
        "description": "Public URL or ref_id returned by open.",
    },
    "pattern": {"type": "string", "maxLength": 500},
    "full_text": {
        "type": "string",
        "maxLength": 500,
        "description": "Find a literal phrase within up to three returned free PDFs.",
    },
    "source": {"type": "string", "enum": ["all", "arxiv", "crossref", "europepmc"]},
    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
    "lineno": {"type": "integer", "minimum": 1},
    "page": {"type": "integer", "minimum": 1},
    "id": {"type": "integer", "minimum": 1},
    "offset": {"type": "integer", "minimum": 0},
    "link_offset": {"type": "integer", "minimum": 0},
    "context": {"type": "integer", "minimum": 0, "maximum": 5},
}


def schema(name: str) -> dict:
    properties = {key: dict(_TYPES[key]) for key in _ARGUMENTS[name]}
    if name in ("images", "literature"):
        properties["limit"]["maximum"] = 30
    return {
        "type": "object",
        "required": _REQUIRED[name],
        "properties": properties,
        "additionalProperties": False,
    }


def execute(name: str, params: dict) -> dict:
    from guanlan.explore import discovery, documents

    spec = schema(name)
    fields = spec["properties"]
    if set(params) - set(fields):
        raise ValueError("不支持的参数")
    for key in spec["required"]:
        if key not in params:
            raise ValueError(f"缺少参数 {key}")
    for key, value in params.items():
        prop = fields[key]
        if prop["type"] == "integer":
            if type(value) is not int or not prop["minimum"] <= value <= prop.get("maximum", 10**8):
                raise ValueError(f"{key} 超出范围")
        elif (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > prop.get("maxLength", 4096)
        ):
            raise ValueError(f"{key} 为空或过长")
        elif "enum" in prop and value not in prop["enum"]:
            raise ValueError(f"{key} 选项无效")
    handlers: dict[str, Callable[..., dict]] = {
        "open": documents.open_document,
        "find": documents.find,
        "click": documents.click,
        "images": discovery.images,
        "literature": discovery.literature,
        "screenshot": documents.screenshot,
    }
    return handlers[name](**params)
