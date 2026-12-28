Source videos/theme/terminal.tape
Set TypingSpeed 12ms
Sleep 1s
Type "kubectl --context docker-desktop -n agno-demo patch configmap app-config"
Type ` --type merge -p '{"data":{"SYSTEM2_MODEL":"qwen3:1.7b"}}'`
Sleep 3s
Enter
Wait+Screen@1m /patched/
Sleep 1s
Type "kubectl --context docker-desktop -n agno-demo rollout restart deploy/app"
Enter
Wait+Screen@1m /restarted/
Type "kubectl --context docker-desktop -n agno-demo rollout status deploy/app"
Enter
Wait+Screen@3m /successfully rolled out/
Sleep 1s
Type "kubectl --context docker-desktop -n agno-demo exec deploy/app -- printenv SYSTEM2_MODEL"
Enter
Wait+Screen@1m /\nqwen3:1.7b/
Sleep 2s
