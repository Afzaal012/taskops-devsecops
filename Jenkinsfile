
pipeline {
    agent any

    options {
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timestamps()
        timeout(time: 60, unit: 'MINUTES')
    }

    triggers {
        pollSCM('H/2 * * * *')
    }

    environment {
        IMAGE_REPO = 'taskops'
        SONAR_HOST_URL = 'http://127.0.0.1:9000'
        KUBECONFIG = '/var/lib/jenkins/.kube/config'
    }

    stages {

        stage('Checkout GitHub') {
            steps {
                checkout scm

                script {
                    def commitId = sh(
                        script: 'git rev-parse --short HEAD',
                        returnStdout: true
                    ).trim()

                    env.IMAGE = "${env.IMAGE_REPO}:${env.BUILD_NUMBER}-${commitId}"
                }

                sh '''
                    mkdir -p reports

                    rm -f reports/unit.xml
                    rm -f reports/selenium.xml
                    rm -f reports/trivy-image.json
                    rm -f coverage.xml

                    echo "Application image: $IMAGE"
                '''
            }
        }

        stage('Install Dependencies') {
            steps {
                sh '''
                    python3 -m venv .venv

                    .venv/bin/python -m pip install --upgrade pip

                    .venv/bin/pip install -r requirements-dev.txt
                '''
            }
        }

        stage('Pytest - Unit Testing') {
            steps {
                sh '''
                    .venv/bin/python -m pytest tests -v \
                        --cov=flaskr \
                        --cov-report=term-missing \
                        --cov-report=xml:coverage.xml \
                        --junitxml=reports/unit.xml
                '''
            }
        }

        stage('SonarQube Analysis') {
            steps {
                withCredentials([
                    string(
                        credentialsId: 'sonar-token',
                        variable: 'SONAR_TOKEN'
                    )
                ]) {
                    sh '''
                        set +x

                        docker run --rm \
                            --network host \
                            --user "$(id -u):$(id -g)" \
                            -e SONAR_HOST_URL \
                            -e SONAR_TOKEN \
                            -e SONAR_USER_HOME=/tmp/.sonar \
                            -v "$WORKSPACE:/usr/src" \
                            sonarsource/sonar-scanner-cli \
                            -Dsonar.working.directory=/tmp/taskops-scannerwork \
                            -Dsonar.qualitygate.wait=true
                    '''
                }
            }
        }

        stage('Trivy Source Scan') {
            steps {
                sh '''
                    docker run --rm \
                        -v "$WORKSPACE:/src:ro" \
                        -v taskops-trivy-cache:/root/.cache/ \
                        aquasec/trivy fs \
                        --scanners vuln,secret \
                        --skip-dirs /src/.venv \
                        --skip-dirs /src/.git \
                        --skip-dirs /src/reports \
                        --severity HIGH,CRITICAL \
                        --ignore-unfixed \
                        --exit-code 1 \
                        /src
                '''
            }
        }

        stage('Docker Build') {
            steps {
                sh '''
                    docker build \
                        --pull \
                        --no-cache \
                        -t "$IMAGE" .

                    docker images "$IMAGE"
                '''
            }
        }

        stage('Trivy Image Scan') {
            steps {
                sh '''
                    docker run --rm \
                        -v /var/run/docker.sock:/var/run/docker.sock \
                        -v taskops-trivy-cache:/root/.cache/ \
                        aquasec/trivy image \
                        --scanners vuln \
                        --format json \
                        --exit-code 0 \
                        "$IMAGE" > reports/trivy-image.json

                    docker run --rm \
                        -v /var/run/docker.sock:/var/run/docker.sock \
                        -v taskops-trivy-cache:/root/.cache/ \
                        aquasec/trivy image \
                        --scanners vuln,secret \
                        --severity HIGH,CRITICAL \
                        --ignore-unfixed \
                        --exit-code 1 \
                        "$IMAGE"
                '''
            }
        }

        stage('Selenium Browser Testing') {
            steps {
                sh '''
                    . .venv/bin/activate

                    bash scripts/browser-test.sh "$IMAGE"
                '''
            }
        }

        stage('Import Image into K3s') {
            steps {
                sh '''#!/bin/bash
                    set -euo pipefail

                    echo "Importing $IMAGE into Kubernetes"

                    docker save "$IMAGE" | \
                        sudo -n /usr/local/bin/k3s ctr \
                        -n k8s.io images import -
                '''
            }
        }

        stage('Kubernetes Deployment') {
            steps {
                sh '''
                    kubectl apply -f kubernetes/namespace.yaml

                    kubectl apply -f kubernetes/pvc.yaml

                    kubectl apply -f kubernetes/service.yaml

                    kubectl -n taskops get secret taskops-secret

                    sed "s|TASKOPS_IMAGE|$IMAGE|g" \
                        kubernetes/deployment.yaml | \
                        kubectl apply -f -
                '''
            }
        }

        stage('Deployment Verification') {
            steps {
                sh '''
                    kubectl -n taskops rollout status \
                        deployment/taskops \
                        --timeout=180s

                    kubectl -n taskops get deployments

                    kubectl -n taskops get pods -o wide

                    kubectl -n taskops get services

                    kubectl -n taskops get pvc
                '''
            }
        }
    }

    post {
        always {
            junit(
                testResults: 'reports/*.xml',
                allowEmptyResults: true
            )

            archiveArtifacts(
                artifacts: 'reports/*,coverage.xml',
                allowEmptyArchive: true
            )
        }

        success {
            echo 'TaskOps DevSecOps Pipeline completed successfully.'
            echo 'Application deployed successfully to Kubernetes.'
        }

        failure {
            echo 'Pipeline failed. Review testing, security or deployment logs.'
        }
    }
}

