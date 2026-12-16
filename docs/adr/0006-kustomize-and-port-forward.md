# Plain Kustomize manifests, port-forward access, Docker registry as fallback

We deploy with Kustomize and a `Makefile`, not with Helm charts of our own, so every resource stays readable for learning. Services are reached through `kubectl port-forward` (`make ports`), because LoadBalancer behaviour in Docker Desktop's kind mode is not reliable. In kind mode, host image builds may not reach the node. If `imagePullPolicy: Never` fails, a `registry:2` container on `localhost:5001` serves our image. It is the one deliberate exception to "everything in Kubernetes".
