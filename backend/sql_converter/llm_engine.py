import json
import os
import re
from typing import Any, Dict, List, Optional
import httpx

from .demo_index import RetrievedDemo, estimate_tokens


DEFAULT_OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")


def extract_thinking_and_body(raw_text: str) -> tuple[str, str]:
    """Separate DeepSeek-R1 style <think>...</think> trace from the final answer."""
    think_matches = re.findall(r"<think>(.*?)</think>", raw_text, flags=re.DOTALL)
    reasoning = "\n".join(m.strip() for m in think_matches if m.strip())
    body = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
    return reasoning, body


def parse_sql_json_response(raw_text: str) -> Dict[str, str]:
    """Parse structured JSON or fallback to extracting SQL from markdown fences."""
    reasoning, body = extract_thinking_and_body(raw_text)

    json_candidate = body
    fenced_json = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", body, flags=re.DOTALL | re.IGNORECASE)
    if fenced_json:
        json_candidate = fenced_json.group(1)
    else:
        brace_match = re.search(r"\{.*\}", body, flags=re.DOTALL)
        if brace_match:
            json_candidate = brace_match.group(0)

    try:
        parsed = json.loads(json_candidate)
        sql = (parsed.get("sql") or "").strip()
        explanation = (parsed.get("explanation") or "").strip()
        if sql:
            return {
                "sql": sql.rstrip(";").strip(),
                "explanation": explanation,
                "reasoning": reasoning,
            }
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass

    fenced_sql = re.search(r"```(?:sql)?\s*(.*?)```", body, flags=re.DOTALL | re.IGNORECASE)
    if fenced_sql:
        sql = fenced_sql.group(1).strip().rstrip(";").strip()
    else:
        stmt_match = re.search(r"((?:WITH|SELECT|INSERT|UPDATE|DELETE)\b.*)", body, flags=re.DOTALL | re.IGNORECASE)
        sql = stmt_match.group(1).strip().rstrip(";").strip() if stmt_match else body.strip()

    return {
        "sql": sql,
        "explanation": "Generated SQL from schema context.",
        "reasoning": reasoning,
    }


def format_demonstrations_block(demonstrations: Optional[List[RetrievedDemo]]) -> str:
    """Format worked Question-SQL demonstration pairs for few-shot prompting."""
    if not demonstrations:
        return ""
    lines = ["### Worked Reference Examples (adapt patterns to the target schema below):"]
    for idx, demo in enumerate(demonstrations, start=1):
        lines.append(f"Example {idx} (Domain: {demo.db_id}):")
        lines.append(f"Question: {demo.question}")
        lines.append(f"SQL: {demo.sql}")
    return "\n".join(lines)


class OllamaClient:
    """Client for local Ollama LLM inference, token accounting, and model discovery."""

    def __init__(self, base_url: Optional[str] = None, timeout: float = 90.0, num_ctx: int = 4096):
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL") or DEFAULT_OLLAMA_URL).rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx

    def list_models(self) -> Dict[str, Any]:
        """Discover locally installed Ollama models."""
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return {"available": False, "models": [], "error": str(exc)}

        models = []
        for m in data.get("models", []):
            details = m.get("details", {})
            models.append(
                {
                    "name": m.get("name"),
                    "parameter_size": details.get("parameter_size", ""),
                    "quantization": details.get("quantization_level", ""),
                    "family": details.get("family", ""),
                    "size_gb": round(m.get("size", 0) / (1024 ** 3), 2),
                }
            )

        def _priority(item: dict) -> tuple:
            name = (item.get("name") or "").lower()
            if "qwen2.5-coder" in name:
                return (0, name)
            if "deepseek-r1" in name:
                return (1, name)
            if "coder" in name or "sql" in name:
                return (2, name)
            return (3, name)

        models.sort(key=_priority)
        return {"available": True, "models": models, "base_url": self.base_url}

    def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.0,
    ) -> Dict[str, Any]:
        """Send a synchronous chat completion request and return text + token usage."""
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self.num_ctx,
            },
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = data.get("message", {}).get("content", "")
        est_prompt = sum(estimate_tokens(m.get("content", "")) for m in messages)
        prompt_tokens = int(data.get("prompt_eval_count") or est_prompt)
        completion_tokens = int(data.get("eval_count") or estimate_tokens(content))
        return {
            "content": content,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        }

    def generate_sql(
        self,
        nl_query: str,
        ddl_context: str,
        dialect: str = "sqlite",
        model: Optional[str] = None,
        demonstrations: Optional[List[RetrievedDemo]] = None,
    ) -> Dict[str, Any]:
        """Generate dialect-accurate SQL + concise explanation with optional few-shot examples."""
        chosen_model = model or DEFAULT_OLLAMA_MODEL
        dialect_label = "SQLite" if dialect == "sqlite" else "MySQL"

        system_prompt = (
            f"You are an expert {dialect_label} database engineer.\n"
            "Translate the user's natural language question into a single, accurate, read-only SQL query "
            "using ONLY the tables, columns, and relationships provided in the target schema below.\n"
            "Rules:\n"
            f"1. Output valid {dialect_label} syntax only.\n"
            "2. Never invent tables or columns that do not appear in the target schema.\n"
            "3. Prefer explicit JOINs over implicit comma joins.\n"
            "4. Only select the columns requested by the question.\n"
            "5. Respond strictly as JSON with keys \"sql\" and \"explanation\".\n"
            'Example: {"sql": "SELECT name, price FROM products ORDER BY price DESC LIMIT 5", "explanation": "Retrieves the 5 highest-priced products."}'
        )

        demo_block = format_demonstrations_block(demonstrations)
        parts = []
        if demo_block:
            parts.append(demo_block)
        parts.append(f"### Target Database Schema ({dialect_label}):\n{ddl_context}")
        parts.append(f"### Question:\n{nl_query}\n\nRespond with JSON only.")
        user_prompt = "\n\n".join(parts)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        chat_res = self.chat(model=chosen_model, messages=messages, temperature=0.0)
        parsed = parse_sql_json_response(chat_res["content"])
        parsed["prompt_tokens"] = chat_res["prompt_tokens"]
        parsed["completion_tokens"] = chat_res["completion_tokens"]
        return parsed

    def repair_sql(
        self,
        nl_query: str,
        failed_sql: str,
        error_message: str,
        ddl_context: str,
        dialect: str = "sqlite",
        model: Optional[str] = None,
        demonstrations: Optional[List[RetrievedDemo]] = None,
    ) -> Dict[str, Any]:
        """Self-correct a failed SQL query using observable AST/EXPLAIN/execution feedback."""
        chosen_model = model or DEFAULT_OLLAMA_MODEL
        dialect_label = "SQLite" if dialect == "sqlite" else "MySQL"

        system_prompt = (
            f"You are a {dialect_label} SQL debugging expert. Fix the broken SQL query based on the "
            "target schema and error feedback. Respond strictly as JSON with keys \"sql\" and \"explanation\"."
        )

        demo_block = format_demonstrations_block(demonstrations)
        parts = []
        if demo_block:
            parts.append(demo_block)
        parts.append(f"### Target Database Schema ({dialect_label}):\n{ddl_context}")
        parts.append(f"### Original Question:\n{nl_query}")
        parts.append(f"### Broken SQL:\n{failed_sql}")
        parts.append(f"### Diagnostic Feedback:\n{error_message}")
        parts.append("Provide the corrected JSON only.")
        user_prompt = "\n\n".join(parts)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        chat_res = self.chat(model=chosen_model, messages=messages, temperature=0.0)
        parsed = parse_sql_json_response(chat_res["content"])
        parsed["prompt_tokens"] = chat_res["prompt_tokens"]
        parsed["completion_tokens"] = chat_res["completion_tokens"]
        return parsed
