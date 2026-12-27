"""
Phase 6A: SymPy-Backed Mathematical Answer Verification Engine & Tamil Linguistic Analyzer.

Independently classifies mathematical questions, detects Tamil mathematical instruction words
and negations (never dropping negations like "சமம் இல்லை"), parses LaTeX into SymPy symbolic
expressions, evaluates all four MCQ options independently, and verifies AI-generated answers.

Verification Statuses (stored separately from answer provenance):
  - MATHEMATICALLY_VERIFIED
  - VERIFICATION_FAILED
  - VERIFICATION_UNSUPPORTED

Never treats syntactically valid LaTeX as proof of mathematical correctness.
Never fabricates a correct answer when symbolic verification is unsupported or ambiguous.
"""
from dataclasses import asdict, dataclass, field
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

# Separate mathematical verification metadata statuses
MATH_VERIFICATION_STATUSES = (
    "MATHEMATICALLY_VERIFIED",
    "VERIFICATION_FAILED",
    "VERIFICATION_UNSUPPORTED",
)

# 1. Mathematical Question Categories (all 10 required categories)
MATH_CATEGORIES = (
    "Simultaneous equations",
    "Algebra",
    "Relations and functions",
    "Set theory",
    "Fractions",
    "Exponents and powers",
    "Geometry",
    "Trigonometry",
    "Statistics",
    "Probability",
)

# 2. Required Tamil Mathematical Instruction Words & Negations
TAMIL_MATH_KEYWORDS: List[Tuple[str, str]] = [
    ("சமம் இல்லை", "NEGATION_NOT_EQUAL"),
    ("சமமில்லை", "NEGATION_NOT_EQUAL"),
    ("அல்லாதது", "NEGATION_EXCEPT"),
    ("தவறான", "NEGATION_INCORRECT"),
    ("அல்ல", "NEGATION_NOT"),
    ("சமம்", "EQUAL"),
    ("சரியான", "CORRECT"),
    ("மிகுதி", "GREATER_OR_MORE"),
    ("குறைவு", "LESS_OR_FEWER"),
    ("வேறுபாடு", "DIFFERENCE"),
]

_NEGATION_ROLES = {"NEGATION_NOT_EQUAL", "NEGATION_EXCEPT", "NEGATION_INCORRECT", "NEGATION_NOT"}

_INLINE_MATH_RE = re.compile(r"\$\$(.*?)\$\$|\$([^$\n]+)\$", re.DOTALL)
_OPT_PREFIX_RE = re.compile(r"^\s*\(?([அஆஇஈ]|[a-dA-D])\)[\.\s:]*(.*)$")
_AI_SELECTED_OPT_RE = re.compile(
    r"(?:சரியான\s*விடை|விடை|correct\s*(?:answer|option))\s*[:\-]?\s*\(?([அஆஇஈ])\)?",
    re.IGNORECASE,
)

_TRANSFORMATIONS = standard_transformations + (implicit_multiplication_application, convert_xor)


@dataclass
class TamilLinguisticAnalysis:
    detected_terms: List[str] = field(default_factory=list)
    detected_roles: List[str] = field(default_factory=list)
    is_negated: bool = False
    polarity: str = "POSITIVE"  # POSITIVE | NEGATED

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MathVerificationResult:
    status: str  # MATHEMATICALLY_VERIFIED | VERIFICATION_FAILED | VERIFICATION_UNSUPPORTED
    category: str
    method: str
    linguistics: Dict[str, Any]
    verified_option_label: Optional[str] = None
    verified_option_text: Optional[str] = None
    matching_options: List[str] = field(default_factory=list)
    option_evaluations: List[Dict[str, Any]] = field(default_factory=list)
    ai_selected_option: Optional[str] = None
    ai_agrees_with_verifier: Optional[bool] = None
    issues: List[str] = field(default_factory=list)
    derivation_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def analyze_tamil_math_linguistics(question_text: str) -> TamilLinguisticAnalysis:
    """Detect Tamil mathematical instruction words and negations without altering question meaning."""
    txt = question_text or ""
    found_terms: List[str] = []
    found_roles: List[str] = []

    # Check multi-word negation ("சமம் இல்லை") BEFORE single-word "சமம்"
    masked = txt
    for term, role in TAMIL_MATH_KEYWORDS:
        if term in masked:
            found_terms.append(term)
            found_roles.append(role)
            if role in _NEGATION_ROLES:
                # Mask matched negation so "சமம் இல்லை" doesn't also trigger plain positive "சமம்"
                masked = masked.replace(term, " ")

    is_negated = any(r in _NEGATION_ROLES for r in found_roles)
    return TamilLinguisticAnalysis(
        detected_terms=found_terms,
        detected_roles=found_roles,
        is_negated=is_negated,
        polarity="NEGATED" if is_negated else "POSITIVE",
    )


def classify_math_question(question_text: str, options: Sequence[str] = ()) -> str:
    """Classify a mathematical question into one of the 10 syllabus categories."""
    combined = (question_text or "") + " " + " ".join(options or [])
    low = combined.lower()

    if re.search(r"நேரியல்\s*சமன்பாடு|தொகுப்பின்\s*தீர்வு|simultaneous", combined) or (
        combined.count("=") >= 2 and re.search(r"[xyz]", low)
    ):
        return "Simultaneous equations"
    if re.search(r"\\sin|\\cos|\\tan|\\cot|\\sec|\\csc|முக்கோணவியல்|trigonometry", low):
        return "Trigonometry"
    if re.search(r"நிகழ்தகவு|probability|பகடை|நாணயம்", low):
        return "Probability"
    if re.search(r"சராசரி|திட்டவிலக்கம்|வீச்சு|புள்ளியியல்|statistics|variance", low):
        return "Statistics"
    if re.search(r"சார்பு|உறவு|வீச்சகம்|மதிப்பகம்|f\s*\(|g\s*\(|வரிசைச்\s*சோடி", low):
        return "Relations and functions"
    if re.search(r"\\cup|\\cap|\\subseteq|\\in|கணம்|set\b", low):
        return "Set theory"
    if re.search(r"முக்கோணம்|வட்டம்|தொடுகோடு|தளங்கள்|சாய்வு|வடிவியல்|geometry", low):
        return "Geometry"
    if re.search(r"\\frac|பின்னம்|விகிதமுறு|சுருங்கிய\s*வடிவம்", low):
        return "Fractions"
    if re.search(r"\^\{?\d+\}?|வர்க்கமூலம்|அடுக்கு|exponent|power", low):
        return "Exponents and powers"
    return "Algebra"


def _extract_braced_group(s: str, start_idx: int) -> Tuple[str, int]:
    """Extract `{...}` starting at `start_idx` handling arbitrary nested braces."""
    if start_idx >= len(s) or s[start_idx] != "{":
        return "", start_idx
    depth = 0
    for i in range(start_idx, len(s)):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return s[start_idx + 1 : i], i + 1
    return s[start_idx + 1 :], len(s)


def _replace_latex_frac(s: str) -> str:
    while r"\frac" in s:
        idx = s.find(r"\frac")
        pos = idx + len(r"\frac")
        while pos < len(s) and s[pos].isspace():
            pos += 1
        num, pos = _extract_braced_group(s, pos)
        while pos < len(s) and s[pos].isspace():
            pos += 1
        den, pos = _extract_braced_group(s, pos)
        if not num or not den:
            break
        s = s[:idx] + f"(({num})/({den}))" + s[pos:]
    return s


def _replace_latex_sqrt(s: str) -> str:
    while r"\sqrt" in s:
        idx = s.find(r"\sqrt")
        pos = idx + len(r"\sqrt")
        while pos < len(s) and s[pos].isspace():
            pos += 1
        body, pos = _extract_braced_group(s, pos)
        if not body:
            break
        s = s[:idx] + f"sqrt({body})" + s[pos:]
    return s


def latex_to_sympy(raw_latex: str) -> Optional[sp.Expr]:
    """Convert a LaTeX math string into a SymPy expression cleanly."""
    if not raw_latex:
        return None
    s = raw_latex.strip().strip("$").strip()
    if not s:
        return None

    # Normalize Unicode math signs
    s = s.replace("−", "-").replace("–", "-").replace("×", "*").replace("÷", "/")
    s = s.replace(r"\left|", "Abs(").replace(r"\right|", ")")
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\left[", "(").replace(r"\right]", ")")
    s = s.replace(r"\div", "/").replace(r"\times", "*").replace(r"\cdot", "*")

    # Handle plain |...| absolute value bars
    while "|" in s:
        i1 = s.find("|")
        i2 = s.find("|", i1 + 1)
        if i2 == -1:
            break
        s = s[:i1] + "Abs(" + s[i1 + 1 : i2] + ")" + s[i2 + 1 :]

    s = _replace_latex_frac(s)
    s = _replace_latex_sqrt(s)

    # Convert ^{...} -> **(...)
    while "^{" in s:
        idx = s.find("^{")
        exp_body, end_pos = _extract_braced_group(s, idx + 1)
        s = s[:idx] + f"**({exp_body})" + s[end_pos:]
    s = re.sub(r"\^([0-9A-Za-z])", r"**(\1)", s)

    # Split adjacent single-letter variables like xz**2 -> x*z**2 or x**8y**4z**10 -> x**8*y**4*z**10
    # Avoid breaking known function names (Abs, sqrt, sin, cos, tan)
    protected = {"Abs": "__ABS__", "sqrt": "__SQRT__", "sin": "__SIN__", "cos": "__COS__", "tan": "__TAN__"}
    for k, v in protected.items():
        s = s.replace(k, v)
    # Insert '*' between ')' and '(' or letter, and between adjacent variable letters
    s = re.sub(r"\)\s*\(", ")*(", s)
    s = re.sub(r"\)\s*([a-zA-Z])", r")*\1", s)
    s = re.sub(r"([0-9])\s*([a-zA-Z(])", r"\1*\2", s)
    s = re.sub(r"(?<![A-Z_])([a-z])(?=[a-z](?![A-Z_]))", r"\1*", s)
    # Handle closing parenthesis of exponent before next variable: x**(8)y -> x**(8)*y
    s = re.sub(r"\)\s*(?=[a-zA-Z])", ")*", s)
    for k, v in protected.items():
        s = s.replace(v, k)

    local_dict: Dict[str, Any] = {
        "Abs": sp.Abs,
        "sqrt": sp.sqrt,
        "sin": sp.sin,
        "cos": sp.cos,
        "tan": sp.tan,
        "pi": sp.pi,
    }
    for ch in "abcdefghijklmnopqrstuvwxyz":
        local_dict[ch] = sp.Symbol(ch, real=True)

    try:
        return parse_expr(s, local_dict=local_dict, transformations=_TRANSFORMATIONS)
    except Exception:
        return None


def _extract_math_segments(text: str) -> List[str]:
    out: List[str] = []
    for m in _INLINE_MATH_RE.finditer(text or ""):
        seg = (m.group(1) or m.group(2) or "").strip()
        if seg:
            out.append(seg)
    return out


def _parse_mcq_options(options: Sequence[str]) -> List[Tuple[str, str]]:
    parsed: List[Tuple[str, str]] = []
    default_labels = ["அ", "ஆ", "இ", "ஈ"]
    for idx, raw in enumerate(options or []):
        m = _OPT_PREFIX_RE.match(raw or "")
        if m:
            parsed.append((m.group(1), m.group(2).strip()))
        else:
            lbl = default_labels[idx] if idx < 4 else str(idx + 1)
            parsed.append((lbl, (raw or "").strip()))
    return parsed


def extract_selected_option_label(answer_text: str) -> Optional[str]:
    """Extract the Tamil option label (அ/ஆ/இ/ஈ) selected by an AI answer."""
    if not answer_text:
        return None
    m = _AI_SELECTED_OPT_RE.search(answer_text)
    if m:
        return m.group(1)
    # Fallback: check first line for "(அ)" etc.
    first_line = answer_text.strip().splitlines()[0] if answer_text.strip() else ""
    m2 = re.search(r"\(([அஆஇஈ])\)", first_line)
    return m2.group(1) if m2 else None


def _exprs_equivalent(e1: sp.Expr, e2: sp.Expr) -> bool:
    """Symbolically & numerically verify whether two SymPy expressions are algebraically identical."""
    try:
        diff = sp.simplify(sp.together(e1 - e2))
        if diff == 0:
            return True
    except Exception:
        pass
    try:
        if sp.simplify(sp.expand(e1 - e2)) == 0:
            return True
    except Exception:
        pass
    # Fallback for expressions containing Abs(): test across positive & negative real test points
    syms = sorted(list((e1.free_symbols | e2.free_symbols)), key=lambda x: x.name)
    if syms and (e1.has(sp.Abs) or e2.has(sp.Abs)):
        test_sets = [
            {s: sp.Rational(2 + i, 1) for i, s in enumerate(syms)},
            {s: sp.Rational(-(3 + i), 1) for i, s in enumerate(syms)},
            {s: sp.Rational(5 + 2 * i, 3) * (-1 if i % 2 else 1) for i, s in enumerate(syms)},
        ]
        try:
            for subs in test_sets:
                v1 = sp.N(e1.subs(subs))
                v2 = sp.N(e2.subs(subs))
                if abs(complex(v1 - v2)) > 1e-9:
                    return False
            return True
        except Exception:
            return False
    return False


def _parse_equation_list(text: str) -> List[sp.Eq]:
    """Extract all `lhs = rhs` equations from inline math segments."""
    eqs: List[sp.Eq] = []
    for seg in _extract_math_segments(text):
        for part in seg.split(","):
            if "=" not in part:
                continue
            lhs_s, rhs_s = part.split("=", 1)
            lhs = latex_to_sympy(lhs_s)
            rhs = latex_to_sympy(rhs_s)
            if lhs is not None and rhs is not None:
                eqs.append(sp.Eq(lhs, rhs))
    return eqs


def _parse_assignment_dict(opt_text: str) -> Optional[Dict[sp.Symbol, sp.Expr]]:
    """Parse an option like `$x = 1, y = 2, z = 3$` into `{x: 1, y: 2, z: 3}`."""
    eqs = _parse_equation_list(opt_text)
    if not eqs:
        return None
    mapping: Dict[sp.Symbol, sp.Expr] = {}
    for eq in eqs:
        if isinstance(eq.lhs, sp.Symbol):
            mapping[eq.lhs] = eq.rhs
        elif isinstance(eq.rhs, sp.Symbol):
            mapping[eq.rhs] = eq.lhs
    return mapping if mapping else None


def verify_math_mcq(
    *,
    question_text: str,
    options: Sequence[str],
    ai_answer_text: Optional[str] = None,
) -> MathVerificationResult:
    """
    Independently solve and verify a Mathematics MCQ using SymPy across all four options.
    """
    ling = analyze_tamil_math_linguistics(question_text)
    cat = classify_math_question(question_text, options)
    parsed_opts = _parse_mcq_options(options)
    ai_opt = extract_selected_option_label(ai_answer_text or "")

    if len(parsed_opts) != 4:
        return MathVerificationResult(
            status="VERIFICATION_FAILED",
            category=cat,
            method="option_count_gate",
            linguistics=ling.to_dict(),
            ai_selected_option=ai_opt,
            issues=[f"Expected 4 MCQ options, found {len(parsed_opts)}."],
        )

    math_segs = _extract_math_segments(question_text)

    # ------------------------------------------------------------------
    # SOLVER 1: Simultaneous Linear Equations (e.g., Q2)
    # ------------------------------------------------------------------
    sys_eqs = _parse_equation_list(question_text)
    if len(sys_eqs) >= 2:
        all_syms = sorted(list(set().union(*(eq.free_symbols for eq in sys_eqs))), key=lambda s: s.name)
        sympy_sol = sp.solve(sys_eqs, all_syms, dict=True)
        matches: List[str] = []
        evals: List[Dict[str, Any]] = []
        for lbl, otxt in parsed_opts:
            assign = _parse_assignment_dict(otxt)
            if not assign:
                evals.append({"option": lbl, "satisfies_all": False, "error": "Could not parse assignments"})
                continue
            residuals = [sp.simplify(eq.lhs.subs(assign) - eq.rhs.subs(assign)) for eq in sys_eqs]
            ok = all(r == 0 for r in residuals)
            evals.append({"option": lbl, "assignment": str(assign), "residuals": [str(r) for r in residuals], "matches": ok})
            if ok:
                matches.append(lbl)
        return _finalize_result(
            cat=cat,
            method="sympy_simultaneous_equation_substitution",
            ling=ling,
            parsed_opts=parsed_opts,
            matches=matches,
            evals=evals,
            ai_opt=ai_opt,
            derivation=f"SymPy solution: {sympy_sol}",
        )

    # ------------------------------------------------------------------
    # SOLVER 2: Square Root (வர்க்கமூலம்) (e.g., Q7)
    # ------------------------------------------------------------------
    if re.search(r"வர்க்கமூலம்|square\s*root", question_text, re.IGNORECASE) and math_segs:
        radicand = latex_to_sympy(math_segs[0])
        if radicand is not None:
            matches = []
            evals = []
            for lbl, otxt in parsed_opts:
                oexpr = latex_to_sympy(otxt)
                if oexpr is None:
                    evals.append({"option": lbl, "matches": False, "error": "Unparseable option"})
                    continue
                # Principal square root must satisfy oexpr**2 == radicand AND be non-negative
                sq_ok = _exprs_equivalent(oexpr**2, radicand)
                # Verify non-negativity on mixed-sign test point
                syms = sorted(list(oexpr.free_symbols), key=lambda s: s.name)
                pos_ok = True
                if syms:
                    subs = {s: sp.Rational(-2 - i, 1) for i, s in enumerate(syms)}
                    try:
                        pos_ok = float(sp.N(oexpr.subs(subs))) >= 0
                    except Exception:
                        pos_ok = False
                ok = sq_ok and pos_ok
                evals.append({"option": lbl, "square_matches_radicand": sq_ok, "non_negative": pos_ok, "matches": ok})
                if ok:
                    matches.append(lbl)
            return _finalize_result(
                cat="Exponents and powers",
                method="sympy_principal_square_root",
                ling=ling,
                parsed_opts=parsed_opts,
                matches=matches,
                evals=evals,
                ai_opt=ai_opt,
                derivation=f"Principal square root of {radicand}",
            )

    # ------------------------------------------------------------------
    # SOLVER 3: Polynomial GCD unknown parameter (மீ.பெ.வ.) (e.g., Q3)
    # ------------------------------------------------------------------
    if re.search(r"மீ\.?\s*பெ\.?\s*வ|gcd|hcf", question_text, re.IGNORECASE) and len(math_segs) >= 3:
        polys = [latex_to_sympy(seg) for seg in math_segs]
        # Identify linear factor (x - r) and polynomial containing unknown k
        x_sym = sp.Symbol("x", real=True)
        k_sym = sp.Symbol("k", real=True)
        factor_expr = next((p for p in polys if p is not None and p.free_symbols == {x_sym} and sp.Poly(p, x_sym).degree() == 1), None)
        k_poly = next((p for p in polys if p is not None and k_sym in p.free_symbols and x_sym in p.free_symbols), None)
        if factor_expr is not None and k_poly is not None:
            roots = sp.solve(sp.Eq(factor_expr, 0), x_sym)
            if len(roots) == 1:
                k_sols = sp.solve(sp.Eq(k_poly.subs(x_sym, roots[0]), 0), k_sym)
                if len(k_sols) == 1:
                    target_k = k_sols[0]
                    matches, evals = [], []
                    for lbl, otxt in parsed_opts:
                        oexpr = latex_to_sympy(otxt)
                        ok = oexpr is not None and _exprs_equivalent(oexpr, target_k)
                        evals.append({"option": lbl, "value": str(oexpr), "matches": ok})
                        if ok:
                            matches.append(lbl)
                    return _finalize_result(
                        cat="Algebra",
                        method="sympy_polynomial_gcd_factor_theorem",
                        ling=ling,
                        parsed_opts=parsed_opts,
                        matches=matches,
                        evals=evals,
                        ai_opt=ai_opt,
                        derivation=f"Root x={roots[0]} substituted into {k_poly}=0 gives k={target_k}",
                    )

    # ------------------------------------------------------------------
    # SOLVER 4: Perfect Square Completion (முழு வர்க்கமாக) (e.g., Q8)
    # ------------------------------------------------------------------
    if re.search(r"முழு\s*வர்க்கமாக|perfect\s*square", question_text, re.IGNORECASE) and math_segs:
        base_poly = latex_to_sympy(math_segs[0])
        if base_poly is not None and len(base_poly.free_symbols) == 1:
            var = next(iter(base_poly.free_symbols))
            matches, evals = [], []
            for lbl, otxt in parsed_opts:
                oexpr = latex_to_sympy(otxt)
                if oexpr is None:
                    evals.append({"option": lbl, "matches": False})
                    continue
                cand = sp.expand(base_poly + oexpr)
                # Check if cand is a perfect square polynomial (all square-free factors have even multiplicity)
                coeff, factors = sp.sqf_list(cand, var)
                is_sq = bool(factors) and coeff > 0 and all(mult % 2 == 0 for _, mult in factors)
                evals.append({"option": lbl, "candidate": str(cand), "is_perfect_square": is_sq, "matches": is_sq})
                if is_sq:
                    matches.append(lbl)
            return _finalize_result(
                cat="Algebra",
                method="sympy_perfect_square_completion",
                ling=ling,
                parsed_opts=parsed_opts,
                matches=matches,
                evals=evals,
                ai_opt=ai_opt,
                derivation=f"Checked {base_poly} + option for polynomial perfect square",
            )

    # ------------------------------------------------------------------
    # SOLVER 5: Expression Equivalence / Simplification / Negation (e.g., Q4, Q5, Q6)
    # ------------------------------------------------------------------
    if len(math_segs) == 1:
        target_expr = latex_to_sympy(math_segs[0])
        if target_expr is not None:
            parsed_opt_exprs = [(lbl, otxt, latex_to_sympy(otxt)) for lbl, otxt in parsed_opts]
            if all(oe is not None for _, _, oe in parsed_opt_exprs):
                matches, evals = [], []
                for lbl, _, oexpr in parsed_opt_exprs:
                    is_eq = _exprs_equivalent(oexpr, target_expr)
                    # Honor Tamil negation ("சமம் இல்லை", "அல்ல", "அல்லாதது", "தவறான")!
                    ok = (not is_eq) if ling.is_negated else is_eq
                    evals.append({
                        "option": lbl,
                        "equivalent_to_target": is_eq,
                        "polarity": ling.polarity,
                        "matches": ok,
                    })
                    if ok:
                        matches.append(lbl)
                return _finalize_result(
                    cat=cat,
                    method="sympy_expression_equivalence_with_negation" if ling.is_negated else "sympy_expression_equivalence",
                    ling=ling,
                    parsed_opts=parsed_opts,
                    matches=matches,
                    evals=evals,
                    ai_opt=ai_opt,
                    derivation=f"Evaluated all 4 options against {target_expr} (polarity={ling.polarity})",
                )

    # Unsupported symbolic type (e.g., purely conceptual/prose geometry Q1)
    return MathVerificationResult(
        status="VERIFICATION_UNSUPPORTED",
        category=cat,
        method="unsupported_symbolic_pattern",
        linguistics=ling.to_dict(),
        ai_selected_option=ai_opt,
        issues=["Question is conceptual or outside supported SymPy symbolic solvers; cannot verify symbolically."],
    )


def _finalize_result(
    *,
    cat: str,
    method: str,
    ling: TamilLinguisticAnalysis,
    parsed_opts: List[Tuple[str, str]],
    matches: List[str],
    evals: List[Dict[str, Any]],
    ai_opt: Optional[str],
    derivation: str,
) -> MathVerificationResult:
    opt_map = {lbl: txt for lbl, txt in parsed_opts}
    if len(matches) == 1:
        v_lbl = matches[0]
        v_txt = opt_map[v_lbl]
        agrees = (ai_opt == v_lbl) if ai_opt is not None else None
        issues: List[str] = []
        status = "MATHEMATICALLY_VERIFIED"
        if agrees is False:
            status = "VERIFICATION_FAILED"
            issues.append(
                f"AI selected option ({ai_opt}), which contradicts SymPy-verified option ({v_lbl}) {v_txt}."
            )
        return MathVerificationResult(
            status=status,
            category=cat,
            method=method,
            linguistics=ling.to_dict(),
            verified_option_label=v_lbl,
            verified_option_text=v_txt,
            matching_options=matches,
            option_evaluations=evals,
            ai_selected_option=ai_opt,
            ai_agrees_with_verifier=agrees,
            issues=issues,
            derivation_summary=derivation,
        )

    if len(matches) > 1:
        return MathVerificationResult(
            status="VERIFICATION_FAILED",
            category=cat,
            method=method,
            linguistics=ling.to_dict(),
            matching_options=matches,
            option_evaluations=evals,
            ai_selected_option=ai_opt,
            ai_agrees_with_verifier=False if ai_opt else None,
            issues=[f"Ambiguous MCQ: multiple options matched mathematically ({', '.join(matches)})."],
            derivation_summary=derivation,
        )

    return MathVerificationResult(
        status="VERIFICATION_FAILED",
        category=cat,
        method=method,
        linguistics=ling.to_dict(),
        matching_options=[],
        option_evaluations=evals,
        ai_selected_option=ai_opt,
        ai_agrees_with_verifier=False if ai_opt else None,
        issues=["No MCQ option matched the mathematically derived solution."],
        derivation_summary=derivation,
    )
