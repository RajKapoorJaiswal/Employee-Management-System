pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    environment {
        BACKEND_IMAGE = 'rajevoprivatecompany-backend:latest'
        FRONTEND_IMAGE = 'rajevoprivatecompany-frontend:latest'
        K8S_NAMESPACE = 'rajevo-peoplehub'
    }

    stages {

        stage('Checkout') {
            steps {
                echo 'Checking out source code from GitHub'

                git branch: 'main',
                    credentialsId: 'github-credentials',
                    url: 'https://github.com/rajkapoor-jaiswal/Employee-Management-System.git'
            }
        }

        stage('Build Backend') {
            steps {
                echo 'Building backend Docker image'

                sh 'docker build -t "$BACKEND_IMAGE" ./backend'
            }
        }

        stage('Build Frontend') {
            steps {
                echo 'Building frontend Docker image'

                sh 'docker build -t "$FRONTEND_IMAGE" ./frontend'
            }
        }

        stage('Load Images into Minikube') {
            steps {
                echo 'Loading application images into Minikube'

                sh 'sudo -n /usr/local/sbin/jenkins-minikube-load-images'
            }
        }

        stage('Deploy to Kubernetes') {
            steps {
                echo 'Applying Kubernetes configurations'

                sh '''
                    kubectl apply -f k8s/namespace.yaml

                    kubectl apply -f k8s/uploads-pvc.yaml -n "$K8S_NAMESPACE"

                    kubectl apply -f k8s/backend-service.yaml -n "$K8S_NAMESPACE"

                    kubectl apply -f k8s/frontend-service.yaml -n "$K8S_NAMESPACE"

                    kubectl apply -f k8s/backend-deployment.yaml -n "$K8S_NAMESPACE"

                    kubectl apply -f k8s/frontend-deployment.yaml -n "$K8S_NAMESPACE"
                '''
            }
        }

        stage('Restart Application') {
            steps {
                echo 'Restarting deployments to use newly built images'

                sh '''
                    kubectl rollout restart deployment/peoplehub-backend \
                        -n "$K8S_NAMESPACE"

                    kubectl rollout restart deployment/peoplehub-frontend \
                        -n "$K8S_NAMESPACE"
                '''
            }
        }

        stage('Verify Deployment') {
            steps {
                echo 'Waiting for backend deployment'

                sh '''
                    kubectl rollout status deployment/peoplehub-backend \
                        -n "$K8S_NAMESPACE" --timeout=180s

                    kubectl rollout status deployment/peoplehub-frontend \
                        -n "$K8S_NAMESPACE" --timeout=180s

                    echo "===== POD STATUS ====="
                    kubectl get pods -n "$K8S_NAMESPACE"

                    echo "===== DEPLOYMENT STATUS ====="
                    kubectl get deployments -n "$K8S_NAMESPACE"

                    echo "===== SERVICE STATUS ====="
                    kubectl get services -n "$K8S_NAMESPACE"
                '''
            }
        }
    }

    post {
        success {
            echo 'SUCCESS: Application deployed successfully to Minikube.'
        }

        failure {
            echo 'FAILED: Check the failed stage in Jenkins console output.'
        }

        always {
            echo 'Jenkins pipeline execution finished.'
        }
    }
}
