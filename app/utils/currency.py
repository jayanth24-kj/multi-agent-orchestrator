import re


RUPEE = "\u20b9"


def format_indian_currency(amount: str | int | float) -> str:
    """Format a number using Indian currency grouping."""

    value = float(str(amount).replace(",", ""))
    is_negative = value < 0
    value = abs(value)

    integer_part, decimal_part = f"{value:.2f}".split(".")

    if len(integer_part) > 3:
        last_three = integer_part[-3:]
        remaining = integer_part[:-3]
        groups = []

        while len(remaining) > 2:
            groups.insert(0, remaining[-2:])
            remaining = remaining[:-2]

        if remaining:
            groups.insert(0, remaining)

        integer_part = ",".join(groups) + "," + last_three

    formatted = f"{RUPEE}{integer_part}.{decimal_part}"
    return "-" + formatted if is_negative else formatted


def format_currency_in_answer(answer: str) -> str:
    """Standardize monetary values into Indian currency formatting."""

    dollar_pattern = r"\$\s*([+-]?\d[\d,]*(?:\.\d+)?)"
    answer = re.sub(
        dollar_pattern,
        lambda match: format_indian_currency(match.group(1)),
        answer,
    )

    inr_prefix_pattern = r"\bINR\s*([+-]?\d[\d,]*(?:\.\d+)?)"
    answer = re.sub(
        inr_prefix_pattern,
        lambda match: format_indian_currency(match.group(1)),
        answer,
        flags=re.IGNORECASE,
    )

    inr_suffix_pattern = r"(?<![\w.])([+-]?\d[\d,]*(?:\.\d+)?)\s*INR\b"
    answer = re.sub(
        inr_suffix_pattern,
        lambda match: format_indian_currency(match.group(1)),
        answer,
        flags=re.IGNORECASE,
    )

    rupee_pattern = RUPEE + r"\s*([+-]?\d[\d,]*(?:\.\d+)?)"
    answer = re.sub(
        rupee_pattern,
        lambda match: format_indian_currency(match.group(1)),
        answer,
    )

    return answer
