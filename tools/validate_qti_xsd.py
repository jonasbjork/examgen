"""Validate an extracted QTI 2.1 package against the official IMS schemas.

Not part of the test suite: it needs network access (the schemas are fetched from
imsglobal.org) and the optional ``xmlschema`` package, which is not a dependency
of examgen. Usage::

    python -m venv /tmp/xv && /tmp/xv/bin/pip install xmlschema
    unzip output/<exam>/<artifact>.qti21.zip -d /tmp/pkg
    /tmp/xv/bin/python tools/validate_qti_xsd.py /tmp/pkg
"""

from __future__ import annotations

import sys
from pathlib import Path

from xmlschema import XMLSchema

QTI_XSD = "http://www.imsglobal.org/xsd/imsqti_v2p1.xsd"
CP_XSD = "http://www.imsglobal.org/xsd/qti/qtiv2p1/qtiv2p1_imscpv1p2_v1p0.xsd"


def main(package: Path) -> int:
    qti, cp = XMLSchema(QTI_XSD), XMLSchema(CP_XSD)
    targets = [
        (package / "imsmanifest.xml", cp),
        (package / "assessment.xml", qti),
        *[(p, qti) for p in sorted((package / "items").glob("*.xml"))],
    ]
    failures = 0
    for path, schema in targets:
        errors = list(schema.iter_errors(str(path)))
        print(("OK   " if not errors else "FAIL ") + str(path.relative_to(package)))
        for error in errors[:5]:
            failures += 1
            print("    ", str(error).splitlines()[0])
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(Path(sys.argv[1])))
