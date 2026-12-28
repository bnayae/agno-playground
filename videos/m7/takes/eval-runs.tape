Source videos/theme/terminal-small.tape
Set TypingSpeed 8ms
Sleep 1s
Type "curl -sS 'http://localhost:7777/eval-runs?limit=18' | python3 -c '"
Enter
Type "import json, sys"
Enter
Type "reply = json.load(sys.stdin)"
Enter
Type `print("stored eval runs:", reply["meta"]["total_count"])`
Enter
Type `for run in reply["data"]:`
Enter
Type `    data = run["eval_data"]`
Enter
Type `    print(run["id"], run["eval_type"], run["name"])`
Enter
Type `    for result in data.get("results") or []:`
Enter
Type `        print("   expected:", result["expected_output"], "| answer:", result["output"], "| score:", result["score"])`
Enter
Type `    if "eval_status" in data:`
Enter
Type `        print("   status:", data["eval_status"])'`
Enter
Wait+Screen@30s /score:/
Sleep 500ms
ScrollUp 60
Sleep 12s
