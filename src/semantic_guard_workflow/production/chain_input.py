"""Check the small explicit input language before handing it to Lean."""

from .validation import require

SCHEMA = "production-chain/inputs-v1"
DRAFT = "production-chain/draft-v1"
FACTS = {"met", "unmet", "conflict", "unconfirmed", "missing"}
RULE = ["name", "fields", "request", "spec", "design", "seen"]
FLOW = ["name", "facts", "jobs"]


def shape(d, keys):
    require(type(d) is dict and set(d) == set(keys), "required keys: " + ", ".join(keys))


def size(xs, lo, hi):
    return type(xs) is list and lo <= len(xs) <= hi


def check_rule(row, draft=False):
    shape(row, RULE)
    names = row["fields"]
    require(size(names, 1, 10), "fields: 1..10")
    require(
        all(type(k) is str and k.strip() and k == k.strip() for k in names) and len(set(names)) == len(names),
        "empty or duplicate field",
    )
    stages = ["request", "spec", "design"]
    require(any(row[k] is not None for k in stages), "no written stage")
    for stage in stages:
        dnf = row[stage]
        if draft and dnf is None:
            continue
        require(size(dnf, 0, 128), stage + " needs a list of alternatives")
        for clause in dnf:
            require(
                size(clause, 0, 40) and all(type(x) is int and 0 < abs(x) <= len(names) for x in clause),
                stage + " has a bad reference",
            )
    if draft and row["seen"] is None:
        return
    require(
        size(row["seen"], len(names), len(names))
        and all(type(x) is bool or (draft and x is None) for x in row["seen"]),
        "observation length or type",
    )


def check_flow(row):
    shape(row, FLOW)
    require(size(row["facts"], 1, 512) and all(type(x) is str and x in FACTS for x in row["facts"]), "facts")
    require(size(row["jobs"], 1, 512), "jobs")
    for op in row["jobs"]:
        require(
            size(op, 3, 3) and op[0] in ("and", "or") and all(type(k) is int and k >= 0 for k in op[1:]),
            "use [and/or, left, right]",
        )
        # Forward references are kept. Lean reports the affected jobs and leaves the rest intact.


def label(v):
    require(type(v) is str and v.strip() and v == v.strip(), "expected a nonempty name")
    v.encode("utf-8")


def named_flow(row):
    shape(row, FLOW)
    require(size(row["facts"], 1, 512) and size(row["jobs"], 1, 512), "facts and jobs")
    names = set()
    for item in row["facts"]:
        shape(item, ("name", "value"))
        label(item["name"])
        require(
            item["name"] not in names and type(item["value"]) is str and item["value"] in FACTS,
            "duplicate fact or unknown state",
        )
        names.add(item["name"])
    for job in row["jobs"]:
        keys = ["name", "op", "left", "right"]
        shape(job, keys + (["expected"] if type(job) is dict and "expected" in job else []))
        for key in ["name", "left", "right"]:
            label(job[key])
        require(job["op"] in ("and", "or") and job["name"] not in names, "connective or duplicate job")
        names.add(job["name"])
        if "expected" in job:
            values = job["expected"]
            require(size(values, 0, 512), "expected names")
            for v in values:
                label(v)
            require(len(set(values)) == len(values), "duplicate expected fact")
        # Missing and future references are left for per-job reporting in Lean.


def validate(data):
    shape(data, ("schema", "rules", "flow"))
    require(data["schema"] in (SCHEMA, DRAFT), "schema")
    draft = data["schema"] == DRAFT
    require(
        all(size(data[key], 0, 256) for key in ("rules", "flow"))
        and 1 <= len(data["rules"]) + len(data["flow"]) <= 256,
        "1..256 cases",
    )
    for group, checker in [
        ("rules", lambda r: check_rule(r, draft)),
        ("flow", named_flow if draft else check_flow),
    ]:
        found = set()
        for row in data[group]:
            checker(row)
            key = row["name"]
            require(
                type(key) is str and key.strip() and key == key.strip() and key not in found,
                "duplicate or empty case",
            )
            found.add(key)
    # Interactive checks examine one decision at a time. Large batch runs use the standalone package.
    effort = sum(
        (1 << len(item["fields"]))
        * (len(item["fields"]) + 2)
        * (
            1
            + sum(1 + len(clause) for stage in ("request", "spec", "design") for clause in item[stage] or [])
        )
        for item in data["rules"]
    )
    require(
        effort <= 3_000_000 and sum(len(f["facts"]) + len(f["jobs"]) for f in data["flow"]) <= 512,
        "split the chain into smaller decisions",
    )
    # JSON may contain escaped code units that are not valid Unicode scalars.
    for row in data["rules"] + data["flow"]:
        for val in [row["name"]] + row.get("fields", []):
            val.encode("utf-8")
