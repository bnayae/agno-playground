Source videos/theme/terminal.tape
Set TypingSpeed 15ms
Sleep 1s
Type "make auth-on"
Enter
Wait+Screen@4m /Auth on/
Sleep 2s
# The old connection to the app ended with its pod, as with `make ports` in the lesson.
Hide
Type "until curl -sf -o /dev/null http://localhost:7777/health; do sleep 1; done; clear; echo ready"
Enter
Wait+Screen@1m /^ready/
Type "clear"
Enter
Sleep 500ms
Show
Type "curl -sS -w '\n%{http_code}\n' http://localhost:7777/agents"
Enter
Wait+Screen@30s /\n401/
Sleep 2s
Type "scripts/app-curl.sh -sS -o /dev/null -w '%{http_code}\n' http://localhost:7777/agents"
Enter
Wait+Screen@30s /\n200/
Sleep 2s
Type "make auth-off"
Enter
Wait+Screen@4m /(?s)deleted.*successfully rolled out/
Sleep 2s
