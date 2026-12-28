Source videos/theme/terminal-small.tape
Set TypingSpeed 10ms
Sleep 1s
Type "kubectl --context docker-desktop -n agno-demo exec deploy/postgres -- psql -U agno -d agno -c \"
Enter
Type `  "select content::json->>'learning' as learning, meta_data->>'namespace' as namespace`
Enter
Type "     from ai.feedback_learnings"
Enter
Type `    order by created_at"`
Enter
Wait+Screen@30s /rows?\)/
Sleep 9s
Type "make feedback-mode M=learning"
Enter
Wait+Screen@4m /FEEDBACK_MODE=learning\./
Sleep 2s
