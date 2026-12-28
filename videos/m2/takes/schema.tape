Source videos/theme/terminal.tape
Set TypingSpeed 12ms
Sleep 500ms
Type "kubectl --context docker-desktop -n agno-demo exec deploy/app -- python -c '"
Enter
Type "import json"
Enter
Type "from agno_demo.decision.gemma import choice_schema"
Enter
Type "from agno_demo.profile import STAGE_Q"
Enter
Type "print(json.dumps(choice_schema(STAGE_Q).model_json_schema(), indent=2))'"
Enter
Wait+Screen@1m /"type": "object"/
Sleep 1s
