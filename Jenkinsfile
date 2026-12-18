pipeline {
    agent any
    options {
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timestamps()
        timeout(time: 60, unit: 'MINUTES')
    }
    triggers { pollSCM('H/2 * * * *') }
    environment {
        IMAGE_REPO = 'YOUR_DOCKERHUB_USERNAME/taskops'
        SONAR_HOST_URL = 'http://127.0.0.1:9000'
        KUBECONFIG = '/var/lib/jenkins/.kube/config'
    }
    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.IMAGE = "${env.IMAGE_REPO}:${env.BUILD_NUMBER}-${sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()}"
                }
                sh 'mkdir -p reports'
            }
        }
        stage('Pytest') {
            steps {
                sh '''
                    python3 -m venv .venv
                    .venv/bin/pip install -r requirements-dev.txt
                    .venv/bin/python -m pytest tests -v --cov=flaskr --cov-report=xml:coverage.xml --junitxml=reports/unit.xml
                '''
            }
        }
        stage('SonarQube and Quality Gate') {
            steps {
                withCredentials([string(credentialsId: 'sonar-token', variable: 'SONAR_TOKEN')]) {
                    sh '''
                        set +x
                        docker run --rm --network host \
                          --user "$(id -u):$(id -g)" \
                          -e SONAR_HOST_URL -e SONAR_TOKEN -e SONAR_USER_HOME=/tmp/.sonar \
                          -v "$WORKSPACE:/usr/src" \
                          sonarsource/sonar-scanner-cli
                    '''
                }
            }
        }
        stage('Trivy Filesystem') {
            steps {
                sh '''
                    docker run --rm -v "$WORKSPACE:/src" -v taskops-trivy-cache:/root/.cache/ \
                      aquasec/trivy fs --scanners vuln,secret --skip-dirs /src/.venv \
                      --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 /src
                '''
            }
        }
        stage('Docker Build') {
            steps { sh 'docker build --pull -t "$IMAGE" .' }
        }
        stage('Trivy Image') {
            steps {
                sh '''
                    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                      -v taskops-trivy-cache:/root/.cache/ \
                      aquasec/trivy image --format json "$IMAGE" > reports/trivy-image.json
                    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                      -v taskops-trivy-cache:/root/.cache/ \
                      aquasec/trivy image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 "$IMAGE"
                '''
            }
        }
        stage('Selenium') {
            steps { sh 'bash scripts/browser-test.sh "$IMAGE"' }
        }
        stage('Docker Push') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub', usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN')]) {
                    sh '''
                        set +x
                        export DOCKER_CONFIG="$(mktemp -d)"
                        trap 'rm -rf "$DOCKER_CONFIG"' EXIT
                        printf '%s' "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin
                        docker push "$IMAGE"
                    '''
                }
            }
        }
        stage('Kubernetes Deploy') {
            steps {
                sh '''
                    kubectl apply -f kubernetes/namespace.yaml
                    kubectl apply -f kubernetes/pvc.yaml
                    kubectl apply -f kubernetes/service.yaml
                    sed "s|TASKOPS_IMAGE|$IMAGE|g" kubernetes/deployment.yaml | kubectl apply -f -
                    kubectl -n taskops rollout status deployment/taskops --timeout=180s
                    kubectl -n taskops get pods,svc,pvc
                '''
            }
        }
    }
    post {
        always {
            junit testResults: 'reports/*.xml', allowEmptyResults: true
            archiveArtifacts artifacts: 'reports/*,coverage.xml', allowEmptyArchive: true
        }
    }
}
