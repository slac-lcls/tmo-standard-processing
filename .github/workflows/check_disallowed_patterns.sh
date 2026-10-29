#!/bin/bash
# File: ci/check_patterns.sh

# Set patterns to search for and their corresponding hints
ERRORS=("breakpoint()" 
        "sys\\.path\\.append\\('/sdf/home/.+'\\)"
        "sys\.path\.append\(\s*[a-zA-Z_][a-zA-Z0-9_]*")
HINTS=("Remove this line"
       "Import from a copy under an experiment directory instead of anyone's home directory"
       "Avoid appending variables to sys.path. Use a predefined string or path.")

# Define ANSI color codes
RED='\033[31m'
YELLOW='\033[33m'
BLUE='\033[34m'
RESET='\033[0m'

# Initialize error and warning counts
ERROR_COUNT=0
WARNING_COUNT=0

# Scan all Python files
# Scope: the path-hacking ban applies to the tmo_preproc package
for FILE in $(find tmo_preproc -name "*.py"); do
  echo "Scanning $FILE..."

  # Check each disallowed pattern with its hint
  for INDEX in "${!ERRORS[@]}"; do
    PATTERN="${ERRORS[$INDEX]}"
    HINT="${HINTS[$INDEX]}"

    # Search for the pattern and include line numbers
    grep -En "$PATTERN" "$FILE" > /tmp/matches.log || continue

    # Process each match
    while IFS=: read -r LINE_NUMBER MATCH; do
      # Check if the match is commented
      if [[ "$MATCH" =~ ^[[:space:]]*# ]]; then
        echo -e "${YELLOW}Warning:${RESET} In $FILE Line $LINE_NUMBER found a disallowed pattern in comments: $MATCH"
        WARNING_COUNT=$((WARNING_COUNT+1))
      else
        echo -e "${RED}Error:${RESET} In $FILE Line $LINE_NUMBER found a disallowed pattern: $MATCH"
        echo -e "${BLUE}Hint:${RESET} $HINT ."
        ERROR_COUNT=$((ERROR_COUNT+1))
      fi
    done < /tmp/matches.log
  done
done

# Summarize results and exit accordingly
echo "Scan complete: $ERROR_COUNT errors, $WARNING_COUNT warnings."
if [[ $ERROR_COUNT -gt 0 ]]; then
  exit 1
fi
