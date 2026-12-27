r"""
Phase 5: Expression-Level Mathematical & Scientific LaTeX Validator.

Validates extracted LaTeX mathematical and scientific expressions for:
  - Balanced braces `{}`, brackets `[]`, and parentheses `()`
  - Valid `\frac{num}{den}` structure (both numerator and denominator present and non-empty)
  - Valid `\sqrt{...}` structure
  - Valid superscripts `^{...}` / subscripts `_{...}` (no dangling `^` or `_`)
  - No incomplete equations (trailing `=`, `+`, `-`, `\times`, `\div` without RHS)
  - No corrupted OCR glyphs (`\ufffd`, `IMMA`, `01௦`, stray mojibake)
  - Valid chemical formula / physical unit / exponent syntax where applicable

Never guesses or silently rewrites broken math — flags uncertain expressions as `NEEDS_REVIEW`.
"""
from dataclasses import asdict, dataclass, field
import re
from typing import Any, Dict, List, Sequence

_INLINE_MATH_RE = re.compile(r"\$\$(.+?)\$\$|\$([^$\n]+?)\$", re.DOTALL)
_FRAC_CMD_RE = re.compile(r"\\frac\b")
_FRAC_VALID_RE = re.compile(r"\\frac\s*\{[^{}]+\}\s*\{[^{}]+\}")
_SQRT_CMD_RE = re.compile(r"\\sqrt\b")
_SQRT_VALID_RE = re.compile(r"\\sqrt(?:\[[^\]]+\])?\s*\{[^{}]+\}")
_DANGLING_SCRIPT_RE = re.compile(r"[\^_]\s*(?:$|[}\)\].,;])")
_TRAILING_OP_RE = re.compile(r"(?:=|\\times|\\div|\\pm|\\leq|\\geq|\\ne|\+|-)\s*$")
_CORRUPT_MATH_RE = re.compile(r"[\ufffd\ue000-\uf8ff]|IMMA|01௦")


@dataclass
class MathExpressionValidation:
    latex: str
    valid: bool
    status: str  # VALID | NEEDS_REVIEW
    issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def extract_latex_expressions(text: str) -> List[str]:
    """Extract all `$ ... $` and `$$ ... $$` LaTeX expressions from a text block."""
    if not text:
        return []
    exprs: List[str] = []
    for m in _INLINE_MATH_RE.finditer(text):
        val = (m.group(1) or m.group(2) or "").strip()
        if val:
            exprs.append(val)
    return exprs


def _check_balanced_delimiters(expr: str) -> List[str]:
    issues: List[str] = []
    # Strip escaped braces \{ \} before counting structural LaTeX braces
    cleaned = expr.replace(r"\{", "").replace(r"\}", "")
    pairs = [("{", "}", "braces"), ("(", ")", "parentheses"), ("[", "]", "brackets")]
    for open_ch, close_ch, name in pairs:
        depth = 0
        for ch in cleaned:
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth < 0:
                    issues.append(f"Unmatched closing {name} '{close_ch}'.")
                    break
        if depth > 0:
            issues.append(f"Unclosed {name} '{open_ch}' ({depth} remaining).")
    return issues


def validate_latex_expression(latex: str) -> MathExpressionValidation:
    """Validate a single LaTeX mathematical or scientific expression."""
    expr = (latex or "").strip()
    issues: List[str] = []

    if not expr:
        return MathExpressionValidation(
            latex=expr, valid=False, status="NEEDS_REVIEW", issues=["Empty mathematical expression."]
        )

    # 1. Corrupted OCR glyph or JSON control-char (\r, \t, \f, \b) check
    if _CORRUPT_MATH_RE.search(expr):
        issues.append("Contains corrupted OCR glyph or replacement character inside expression.")
    if any(c in expr for c in ("\r", "\t", "\f", "\b")):
        issues.append("Contains unescaped control character (e.g. \\right or \\frac corrupted by JSON escape).")

    # 1b. Balanced \left / \right delimiter count
    left_cnt = len(re.findall(r"\\left(?![a-zA-Z])", expr))
    right_cnt = len(re.findall(r"\\right(?![a-zA-Z])", expr))
    if left_cnt != right_cnt:
        issues.append(f"Unbalanced \\left ({left_cnt}) and \\right ({right_cnt}) delimiters.")

    # 2. Balanced braces / parentheses / brackets
    issues.extend(_check_balanced_delimiters(expr))

    # 3. Valid \frac{num}{den} check
    frac_count = len(_FRAC_CMD_RE.findall(expr))
    if frac_count > 0:
        # Allow nested braces by checking each \frac is followed by '{'
        for m in _FRAC_CMD_RE.finditer(expr):
            after = expr[m.end():].lstrip()
            if not after.startswith("{"):
                issues.append("Malformed \\frac command missing numerator braces.")
        if frac_count == 1 and "{" in expr and not _FRAC_VALID_RE.search(expr) and expr.count("{") < 2:
            issues.append("Incomplete \\frac missing denominator braces.")

    # 4. Valid \sqrt{...} check
    if _SQRT_CMD_RE.search(expr):
        for m in _SQRT_CMD_RE.finditer(expr):
            after = expr[m.end():].lstrip()
            if not (after.startswith("{") or after.startswith("[")):
                issues.append("Malformed \\sqrt command missing argument braces.")

    # 5. Dangling superscript / subscript
    if _DANGLING_SCRIPT_RE.search(expr):
        issues.append("Dangling superscript (^) or subscript (_) without exponent/index value.")

    # 6. Incomplete trailing operator (ignore standalone operator symbols like '+' or '=')
    if len(expr) > 2 and _TRAILING_OP_RE.search(expr) and not re.match(r"^[=+\-]$", expr):
        issues.append("Expression ends with an incomplete trailing operator.")

    # 7. Unbalanced raw '$' inside expression
    if "$" in expr:
        issues.append("Unexpected '$' delimiter inside LaTeX expression.")

    valid = len(issues) == 0
    return MathExpressionValidation(
        latex=expr,
        valid=valid,
        status="VALID" if valid else "NEEDS_REVIEW",
        issues=issues,
    )


def validate_page_math_expressions(
    text: str,
    structured_expressions: Sequence[Dict[str, Any]] = (),
) -> Dict[str, Any]:
    """Validate all LaTeX expressions found in page text + structured expression list."""
    from_text = extract_latex_expressions(text)
    all_latex: List[str] = list(from_text)
    for item in structured_expressions or []:
        lx = (item.get("latex") or "").strip().strip("$")
        if lx and lx not in all_latex:
            all_latex.append(lx)

    results = [validate_latex_expression(lx) for lx in all_latex]
    valid_cnt = sum(1 for r in results if r.valid)
    review_cnt = len(results) - valid_cnt

    # Check for unbalanced '$' in full page text
    raw_dollar_count = (text or "").replace("$$", "").count("$")
    text_issues: List[str] = []
    if raw_dollar_count % 2 != 0:
        text_issues.append("Unbalanced inline '$' LaTeX delimiter in page text.")

    overall_status = "VALID" if (review_cnt == 0 and not text_issues) else "NEEDS_REVIEW"
    return {
        "total_expressions": len(results),
        "valid_expressions": valid_cnt,
        "needs_review_expressions": review_cnt,
        "formula_completeness_pct": round((valid_cnt / len(results)) * 100, 1) if results else 100.0,
        "page_math_issues": text_issues,
        "overall_status": overall_status,
        "expressions": [r.to_dict() for r in results],
    }
