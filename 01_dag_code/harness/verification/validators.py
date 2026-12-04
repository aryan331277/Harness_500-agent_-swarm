def validate_finding(r: dict) -> list[str]:
    errs = []
    if not r.get("finding"): errs.append("empty finding")
    if r.get("confidence", 0) < 0 or r.get("confidence", 0) > 1: errs.append("confidence out of range")
    return errs
