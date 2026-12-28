Source videos/theme/terminal-small.tape
Hide
Type "source videos/theme/keep.sh m6; clear"
Enter
Sleep 500ms
Show
Sleep 1500ms
Type "make evaluate T=NVDA"
Sleep 500ms
Enter
Wait+Screen@15m /"team_session_id"/
Sleep 3s
Hide
Type "run_id=$(kept_run); clear"
Enter
Sleep 500ms
Show
Type "kubectl --context docker-desktop -n agno-demo exec deploy/postgres -- psql -U agno -d agno -c \"
Enter
Type `  "select status, run_data->>'paused_step_name' as waits_at,`
Enter
Type "          run_data->'step_requirements'->0->>'confirmation_message' as question"
Enter
Type "     from ai.agno_runs"
Enter
Type `    where run_id = '$run_id'"`
Enter
Wait+Screen@30s /1 row/
Sleep 3s
