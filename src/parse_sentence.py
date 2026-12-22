"""Private stdin/stdout bridge to the grammar project's spaCy environment."""

import json
import sys

if __name__ == "__main__":
    sys.path.insert(0, sys.argv[1])
    import analyze

    print(json.dumps(analyze.analyze(sys.stdin.read(), analyze.concept_index(sys.argv[2]))))
