"""Private stdin/stdout bridge to the local spaCy parser."""

import json
import sys

if __name__ == "__main__":
    from grammar import analyze

    print(json.dumps(analyze.analyze(sys.stdin.read(), analyze.concept_index(sys.argv[1]))))
