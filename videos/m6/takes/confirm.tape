Source videos/theme/terminal-small.tape
Set TypingSpeed 8ms
Sleep 1s
Type "curl -sS -m 300 http://localhost:7777/agents/guarded-analyst/runs \"
Enter
Type "  -F 'message=What is the current stock price of NVDA? Use the tool.' \"
Enter
Type "  -F stream=false > /tmp/paused.json"
Enter
Sleep 1s
Wait@5m /^\$ ?$/
Type "python3 -c '"
Enter
Type "import json"
Enter
Type `run = json.load(open("/tmp/paused.json"))`
Enter
Type `for key in ["status", "run_id", "session_id", "content"]:`
Enter
Type `    print(key + ":", run[key])`
Enter
Type `for tool in run.get("tools") or []:`
Enter
Type `    print("tool:", tool["tool_name"], tool["tool_args"], "result:", tool["result"])'`
Enter
Wait+Screen@30s /result: None/
Sleep 3s
Type "python3 -c '"
Enter
Type "import json"
Enter
Type `run = json.load(open("/tmp/paused.json"))`
Enter
Type `calls = [tool for tool in run["tools"] if tool["requires_confirmation"]]`
Enter
Type "for call in calls:"
Enter
Type `    call["confirmed"] = True`
Enter
Type `json.dump(calls, open("/tmp/decision.json", "w"))'`
Enter
Sleep 1s
Hide
Type `session_id=$(python3 -c 'import json; print(json.load(open("/tmp/paused.json"))["session_id"])')`
Enter
Type `run_id=$(python3 -c 'import json; print(json.load(open("/tmp/paused.json"))["run_id"])'); clear`
Enter
Sleep 1s
Show
Type `curl -sS -m 300 "http://localhost:7777/agents/guarded-analyst/runs/$run_id/continue" \`
Enter
Type "  -F 'tools=</tmp/decision.json' \"
Enter
Type `  -F "session_id=$session_id" \`
Enter
Type "  -F stream=false | python3 -c '"
Enter
Type "import json, sys"
Enter
Type "run = json.load(sys.stdin)"
Enter
Type `print(run["status"])`
Enter
Type `for tool in run.get("tools") or []:`
Enter
Type `    print("tool:", tool["tool_name"], "result:", tool["result"])`
Enter
Type `print(run["content"])'`
Enter
Wait+Screen@5m /COMPLETED/
Sleep 3s
