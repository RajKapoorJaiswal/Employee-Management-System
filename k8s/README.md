# Rajevo PeopleHub - Kubernetes Deployment

## Requirements
- Docker
- Minikube
- kubectl
- MySQL 8+
- Backend and frontend Docker images

## Namespace
kubectl apply -f k8s/namespace.yaml

## Build and load images
Build the backend and frontend images using their respective Dockerfiles.
Load both images into Minikube before deploying.

## Create Kubernetes Secret
From the project root:

kubectl create secret generic peoplehub-backend-secret \
  --namespace rajevo-peoplehub \
  --from-env-file=backend/.env

Never commit backend/.env or real Kubernetes Secret files.

## Deploy application
kubectl apply -f k8s/uploads-pvc.yaml
kubectl apply -f k8s/backend-deployment.yaml
kubectl apply -f k8s/backend-service.yaml
kubectl apply -f k8s/frontend-deployment.yaml
kubectl apply -f k8s/frontend-service.yaml

## Verify
kubectl get deployments,pods,services,pvc -n rajevo-peoplehub

## Access application
kubectl port-forward -n rajevo-peoplehub \
  svc/peoplehub-frontend 18080:80

Open http://localhost:18080

## Important
- Backend MySQL connection currently uses 192.168.0.101:3307.
- Update MYSQL_HOST if the database host changes.
- The MySQL database runs outside Kubernetes.
- Uploaded documents are stored in peoplehub-uploads-pvc.
- imagePullPolicy is Never; images must already exist in Minikube.
- Do not delete the PVC if uploaded documents must be preserved.
