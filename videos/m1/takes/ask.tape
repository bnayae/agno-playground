# Step 3 of lesson 1.
Source videos/theme/terminal.tape
Set TypingSpeed 12ms
Sleep 500ms
Type "curl -sS -m 600 http://localhost:7777/agents/market-analyst/runs \"
Enter
Type "  -F 'message=What is the NVDA price trend over the last year?' \"
Enter
Type "  -F stream=false | python3 -c '"
Enter
Type "import json, sys"
Enter
Type "run = json.load(sys.stdin)"
Enter
Type `print("run_id:", run["run_id"])`
Enter
Type `print("model: ", run["model"])`
Enter
Type `for tool in run.get("tools") or []:`
Enter
Type `    print("tool:  ", tool["tool_name"], tool["tool_args"])`
Enter
Type `    print("result:", tool["result"])`
Enter
Type `print("answer:", run.get("content"))'`
# The voice first explains the command, up to "A few lines of Python".
Sleep 7s
Enter
Wait+Screen@10m /\nanswer: /
Sleep 1s
