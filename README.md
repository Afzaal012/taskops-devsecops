# TaskOps — End-to-end DevSecOps lab
## Read this first
This is an integration starter kit, not an already deployed system. The reference
application is Flaskr (Pallets Flask tutorial, pinned to tag 3.1.3), a blog with
registration, login and post CRUD. Its existing database is SQLite, not PostgreSQL.
Consequently Kubernetes uses ONE replica with persistent local storage and Recreate
strategy. For multi-replica production, migrate to PostgreSQL, add migrations and
use a separate database service. This is a private, single-node educational lab.
It is not a high availability or production design.

You will use:
- Windows laptop + Ubuntu VM or WSL Ubuntu as the administration machine.
- AWS Ubuntu 24.04 EC2, x86_64, t3.xlarge (16 GiB memory) with 60 GiB disk.
- Jenkins and Docker on EC2, K3s Kubernetes on the same EC2.
- SonarQube Community Build in Docker, Selenium Chrome in temporary Docker containers.
- Trivy in Docker, Docker Hub for images, Helm + Prometheus/Grafana in Kubernetes.

AWS charges may apply for compute, EBS, public IPv4, data transfer, etc. Check AWS
pricing before applying Terraform. Destroy the lab once finished. The small-size
free tier should not be assumed sufficient for all these concurrent services.
The Terraform default region is ap-south-1; change if needed. Only your public IPv4
address is allowed SSH. Access everything else through SSH tunnels. Jenkins has
root-equivalent Docker group privileges and a cluster-admin kubeconfig for this
trusted, disposable lab; never expose it publicly or execute untrusted PRs.
Do not use this design for a public production app.

## 1. Import the GitHub source (Ubuntu admin machine)
Extract the ZIP, open an Ubuntu terminal inside the TaskOps folder.
Install basic tools:
```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip curl unzip gnupg openssh-client
bash scripts/import-upstream.sh
ls -la
```
The script downloads upstream code, copies only Flaskr and upstream tests, records
the original commit in UPSTREAM.md and preserves the original license in
LICENSE.upstream. It deliberately does not copy the Flask framework repository.
If importing a different app, WSGI entrypoint, Dockerfile, Selenium selectors and
database deployment must change.

Local execution:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest tests -v
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
waitress-serve --listen=127.0.0.1:8080 wsgi:application
```
Open http://127.0.0.1:8080 in the Ubuntu browser (or forwarded from the VM).
Register, log in, create a blog post, edit and delete it. /healthz is the probe
and /metrics exposes Prometheus metrics. Stop the server with Ctrl+C.

## 2. Create a GitHub repository
Create a new EMPTY repository named taskops-devsecops on github.com.
Replace YOUR_GITHUB_USERNAME. Preserve the upstream license and attribution.
Use GitHub HTTPS authentication (personal access token when prompted) or SSH.
Before pushing, replace YOUR_DOCKERHUB_USERNAME in Jenkinsfile with your real
account name; create public Docker Hub repository taskops in your Docker Hub
account. A public image repo simplifies K3s pulling without registry credentials.
```bash
git init
git add .
git status
git commit -m "Import Flaskr and add DevSecOps integrations"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/taskops-devsecops.git
git push -u origin main
```
Never commit .env, AWS keys, Sonar tokens, SSH private keys, Kubernetes secrets or
Terraform state. Inspect git status before committing. A private GitHub repository
is also fine; provide read credentials inside Jenkins.

## 3. Install Terraform, AWS CLI and Ansible on the admin machine
Terraform official Ubuntu repository:
```bash
wget -O - https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(. /etc/os-release && echo "$VERSION_CODENAME") main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update
sudo apt install -y terraform ansible
terraform version
ansible --version
```
For an x86_64 admin machine, AWS CLI v2:
```bash
curl -fLo /tmp/awscliv2.zip https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip
unzip -q /tmp/awscliv2.zip -d /tmp/awscli-install
sudo /tmp/awscli-install/aws/install
aws --version
```
If AWS CLI is already installed, skip installation. Prefer AWS IAM Identity Center
if your account supports it (aws configure sso, aws sso login, AWS_PROFILE).
Otherwise configure a dedicated IAM user with necessary EC2, VPC and SSM read
permissions, not the root account. Keep all credentials private.
```bash
aws configure
aws sts get-caller-identity
ssh-keygen -t ed25519 -f ~/.ssh/taskops -C taskops-lab
```
Use a passphrase and ssh-agent if appropriate. Determine your own public IPv4
address using your network/router or trusted IP lookup; no need to share it with
anyone. Edit terraform/terraform.tfvars to set YOUR_PUBLIC_IP/32.
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
nano terraform.tfvars
terraform init
terraform fmt
terraform validate
terraform plan -out taskops.tfplan
# Review all resources and billing first, then:
terraform apply taskops.tfplan
terraform output -raw public_ip
cd ..
```
The Terraform code creates VPC, public subnet, internet gateway, route, security
group, SSH public key, encrypted root volume and instance. It looks up a current
Ubuntu AMI using Canonical's public SSM parameter. If your selected region does
not publish it, check the actual Ubuntu AMI ID and parameter in that region.
The VPC CIDR avoids conflicting with the default K3s Pod CIDR.

## 4. Configure EC2 with Ansible (admin machine)
```bash
IP=$(terraform -chdir=terraform output -raw public_ip)
ssh -i ~/.ssh/taskops ubuntu@"$IP"
# Verify SSH host key with your instance information. Exit EC2:
exit
cp ansible/inventory.ini.example ansible/inventory.ini
nano ansible/inventory.ini
# Replace YOUR_EC2_IP with the Terraform output.
ansible -i ansible/inventory.ini lab -m ping
ansible-playbook -i ansible/inventory.ini ansible/playbook.yml
ssh -i ~/.ssh/taskops ubuntu@"$IP"
```
Ansible installs Java 21, Jenkins, Docker, Python tools, K3s and grants lab
permissions. Jenkins runs as a system service. Reconnecting refreshes ubuntu
Docker group membership. On EC2 verify:
```bash
docker --version
docker ps
java -version
sudo systemctl status jenkins --no-pager
sudo k3s kubectl get nodes
sudo k3s kubectl get pods -A
sudo -u jenkins env KUBECONFIG=/var/lib/jenkins/.kube/config kubectl get nodes
```
If provisioning fails, fix the reported task and rerun the playbook. K3s may
take a few minutes to become Ready. Ansible installation script uses the current
stable K3s release; pin the reviewed version for a reproducible submission.

## 5. Run Docker locally on EC2
Clone your new project onto EC2. For private repositories authenticate securely.
```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/taskops-devsecops.git
cd taskops-devsecops
docker build -t taskops:local .
docker run -d --name taskops-demo -p 127.0.0.1:18080:8080 \
  -e SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')" \
  -v taskops-demo-data:/data taskops:local
curl -f http://127.0.0.1:18080/healthz
docker logs taskops-demo
docker rm -f taskops-demo
```
Optional Docker Compose: if 'docker compose version' is available, create a local
.env with a random SECRET_KEY and use 'docker compose up --build -d' and
'docker compose down'. The compose file uses port 8080, so run it on your local
Docker Desktop/Ubuntu machine, NOT on EC2 where Jenkins uses 8080.
The Dockerfile packages Python, dependencies and app, runs Waitress and uses a
non-root UID 10001. The named volume stores the database outside the container.

## 6. Run tests on EC2
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
mkdir -p reports
.venv/bin/python -m pytest tests -v --cov=flaskr --cov-report=xml:coverage.xml --junitxml=reports/unit.xml
bash scripts/browser-test.sh taskops:local
```
The browser-test script creates a private Docker network, a temporary app
container and a Chrome Selenium server. Selenium tests register, log in,
create, edit and delete a post and reject invalid login. The test app never
touches the deployed database. Its browser and app containers are cleaned up.
The Pytest suite originates from Flaskr. Keep its test data and fixtures.
Reports are generated in reports/ and coverage.xml.

## 7. Start SonarQube Community Build (EC2)
For educational use only we use the embedded evaluation database, not production
database configuration.
```bash
docker volume create sonar-data
docker volume create sonar-extensions
docker volume create sonar-logs
docker run -d --name sonarqube --restart unless-stopped \
  -p 127.0.0.1:9000:9000 \
  --ulimit nofile=131072:131072 --ulimit nproc=8192:8192 \
  -v sonar-data:/opt/sonarqube/data \
  -v sonar-extensions:/opt/sonarqube/extensions \
  -v sonar-logs:/opt/sonarqube/logs \
  sonarqube:community
docker logs -f sonarqube
```
Wait for the operational log, use Ctrl+C to leave logs (container stays running).
In a separate Ubuntu admin-machine terminal:
```bash
IP=$(terraform -chdir=terraform output -raw public_ip)
ssh -i ~/.ssh/taskops -N -L 8080:127.0.0.1:8080 -L 9000:127.0.0.1:9000 ubuntu@"$IP"
```
Keep this SSH tunnel open. Visit http://localhost:9000. Initial credentials
are admin/admin; change immediately. Create a local project with key taskops.
Generate a project analysis token under account/security or project setup. Save
it securely; never commit the token. The Sonar scanner reads coverage.xml and
sonar-project.properties and polls the quality gate. If gate fails, fix issues;
do not bypass it just to pass a demonstration.

## 8. Run Trivy (EC2)
```bash
docker run --rm -v "$PWD:/src" -v taskops-trivy-cache:/root/.cache/ aquasec/trivy fs --scanners vuln,secret --skip-dirs /src/.venv /src
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v taskops-trivy-cache:/root/.cache/ aquasec/trivy image taskops:local
docker run --rm -v "$PWD:/src" aquasec/trivy config /src/kubernetes
```
Initial scans download databases and may take time. Pipeline fails for fixable
HIGH/CRITICAL vulnerabilities and high/critical secret findings. Unfixed
vulnerabilities remain in the full image report for review. Configuration scan
above is a separate manual check; review exceptions such as volume permissions
init container. Update dependencies and base image and rerun if issues are found.
Never suppress real findings indiscriminately.

## 9. Initialize Kubernetes (EC2)
```bash
sudo kubectl apply -f kubernetes/namespace.yaml
sudo kubectl apply -f kubernetes/pvc.yaml
sudo kubectl apply -f kubernetes/service.yaml
# Create once only; preserve across pipeline builds.
sudo kubectl -n taskops create secret generic taskops-secret \
  --from-literal=SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
sudo kubectl -n taskops get secret,pvc,svc
```
On first deploy the Jenkinsfile replaces TASKOPS_IMAGE with the Docker Hub tag.
Do not apply the unrendered Deployment directly. The single replica mounts the
SQLite PVC; Recreate prevents overlapping writers. K3s local storage survives
pod replacement but not the destruction of the EC2 disk. Do not scale it to 3.
Optional manual first deploy after building/pushing an image:
```bash
IMAGE=YOUR_DOCKERHUB_USERNAME/taskops:YOUR_TAG
sed "s|TASKOPS_IMAGE|$IMAGE|g" kubernetes/deployment.yaml | sudo kubectl apply -f -
sudo kubectl -n taskops rollout status deployment/taskops
```

## 10. Configure Jenkins (browser over SSH tunnel)
On EC2 get initial administrator password:
```bash
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
```
Open http://localhost:8080 using the tunnel from section 7.
Unlock Jenkins, install suggested plugins, create admin user. Confirm Pipeline,
Git, Credentials Binding, JUnit and Timestamper plugins are installed. Do not
enable jobs from untrusted repositories or pull requests.

Create credentials in Manage Jenkins > Credentials > System > Global credentials:
- Secret text: SonarQube project token, ID sonar-token.
- Username with password: Docker Hub username and scoped access token, ID dockerhub.
- If private GitHub repo: Git credentials with read-only token or SSH key.
Never store actual tokens in the Jenkinsfile.

New Item > Pipeline > taskops > Pipeline script from SCM > Git
Repository URL: your own GitHub repo
Credentials: Git read credentials if private
Branch: */main
Script Path: Jenkinsfile
Save and choose Build Now. First run discovers pollSCM trigger; subsequent
pushes are detected at roughly two-minute polling intervals without exposing
Jenkins. For a public HTTPS reverse proxy with authentication/TLS you could use
GitHub webhooks instead; not necessary in this private lab.

Jenkins stages:
1 Checkout: pull source; compute unique tag build number + Git SHA.
2 Pytest: install dependencies and run the original app tests.
3 SonarQube: scan with Dockerized Sonar scanner and wait for the quality gate.
4 Trivy Filesystem: examine dependency files and secrets.
5 Docker Build: create the tagged container image.
6 Trivy Image: archive full vulnerability report and block fixable serious issues.
7 Selenium: use a disposable browser and application.
8 Docker Push: upload the tested image with securely bound Docker Hub token.
9 Kubernetes Deploy: render image into manifest, apply and verify rollout.
Post always: publish JUnit reports and archive scans/coverage when available.
A failed test, scanner, push or rollout should fail the job.

Verification:
```bash
sudo kubectl -n taskops get pods,svc,pvc
sudo kubectl -n taskops describe deployment taskops
sudo kubectl -n taskops logs deployment/taskops
sudo kubectl -n taskops port-forward svc/taskops 8081:8080
```
Leave port-forward active. Open a separate admin terminal (inside repo):
```bash
IP=$(terraform -chdir=terraform output -raw public_ip)
ssh -i ~/.ssh/taskops -N -L 8081:127.0.0.1:8081 ubuntu@"$IP"
```
Open http://localhost:8081. Create a post, run a new build and verify data
remains available. To demonstrate continuous integration, edit a template,
commit/push to main, wait for Jenkins polling and inspect the new image tag.

## 11. Install Prometheus and Grafana using Helm (EC2)
If Helm is not installed:
```bash
curl -fLo /tmp/get-helm-3.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3
# Inspect the downloaded official install script before execution.
bash /tmp/get-helm-3.sh
helm version
```
Use Helm as root for the admin kubeconfig (the root home owns Helm repo config):
```bash
sudo helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
sudo helm repo update
sudo helm search repo prometheus-community/kube-prometheus-stack --versions | head
sudo helm --kubeconfig /etc/rancher/k3s/k3s.yaml upgrade --install obs prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace -f monitoring/values.yaml --wait --timeout 15m
sudo kubectl apply -f monitoring/servicemonitor.yaml
sudo kubectl apply -f monitoring/alert-rules.yaml
sudo kubectl -n monitoring get pods
sudo kubectl -n monitoring get svc
sudo kubectl -n monitoring get servicemonitors,prometheusrules
```
Record the installed chart version; use --version with that reviewed value for
repeatability. Monitor memory with 'free -h' and disk with 'df -h'. If workloads
are Pending, inspect 'kubectl describe pod'; all-in-one EC2 is a lab compromise.
Prometheus targets discover the application service by app=taskops label.
Grafana dashboard provisioning is included in kube-prometheus-stack.
Metrics for the app come from wsgi.py. The alert rules are visible in Prometheus;
email/Slack receivers are not configured by default.

Use separate EC2 terminal sessions for port-forwarding:
```bash
sudo kubectl -n monitoring port-forward svc/obs-grafana 3000:80
# Another EC2 terminal:
sudo kubectl -n monitoring port-forward svc/obs-kube-prometheus-stack-prometheus 9090:9090
```
If service names differ, use the names from 'kubectl -n monitoring get svc'.
On your admin machine:
```bash
IP=$(terraform -chdir=terraform output -raw public_ip)
ssh -i ~/.ssh/taskops -N -L 3000:127.0.0.1:3000 -L 9090:127.0.0.1:9090 ubuntu@"$IP"
```
Get Grafana password privately from EC2:
```bash
sudo kubectl -n monitoring get secret obs-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
```
Open http://localhost:3000, user admin and retrieved password; change it.
Open http://localhost:9090, check Status > Targets for an UP taskops target.
In Grafana create a dashboard, select Prometheus data source, add panels:

Requests per second:
```promql
sum(rate(flaskr_http_requests_total[5m]))
```
Requests by status:
```promql
sum by (status) (rate(flaskr_http_requests_total[5m]))
```
95th percentile latency:
```promql
histogram_quantile(0.95, sum by (le) (rate(flaskr_http_request_duration_seconds_bucket[5m])))
```
Application availability:
```promql
up{namespace="taskops",service="taskops"}
```
Application pod memory:
```promql
sum(container_memory_working_set_bytes{namespace="taskops",container="app"})
```
App CPU cores:
```promql
sum(rate(container_cpu_usage_seconds_total{namespace="taskops",container="app"}[5m]))
```
Generate traffic by browsing the app. Queries need a few scrapes before rates
appear. Built-in Kubernetes dashboards also show node and pod resources.
Save your dashboard; export its JSON via Grafana and commit to monitoring/ if
you want to reproduce it. Do not export secrets. For real alert delivery,
configure Alertmanager receivers securely and test the receiver.

## 12. Viva and evidence checklist
Capture actual outputs (not fabricated):
- GitHub source and commit history
- terraform plan/apply, EC2 instance, security group
- Ansible successful play recap
- Docker build and docker ps
- Pytest & Selenium JUnit results
- SonarQube dashboard and Quality Gate
- Trivy vulnerability findings / report
- Jenkins successful stage visualization
- Docker Hub image with unique tag
- Kubernetes pod, service and PVC status
- Prometheus UP target and firing/resolved test alerts
- Grafana app and Kubernetes dashboards
- Application correctly deployed after new commit

Security gate demonstration: introduce a harmless failing test then push,
observe failed pipeline, fix and push again. Never insert a real secret.

## 13. Troubleshooting
- AWS access denied: check your identity and relevant IAM permissions.
- SSH timeout: verify EC2 is running, public IP and the /32 rule. Never open all
  ports to the internet to fix this.
- Docker permission denied: reconnect after Ansible; verify groups ubuntu/jenkins.
- Jenkins scanner fails: verify Sonar server and project token, scanner write
  access to workspace; read exact scanner logs.
- Quality gate / Trivy fail: fix and rerun; reports are evidence, not guarantees.
- Selenium timeout: check docker ps/logs and available EC2 storage/RAM.
- ImagePullBackOff: inspect image tag/repo visibility and pod events.
- PVC Pending: verify local-path storage class and scheduled workload.
- App fails: verify secret and pod logs, not the secret value in logs.
- Prometheus missing target: inspect ServiceMonitor and service labels, then targets.
- EC2 full: inspect disk use; remove only unused build/test artifacts, not DB volumes.

## 14. Clean up
Export documentation and screenshots first, then back up data if necessary.
Stop SSH port forwards. On your Ubuntu admin machine inside project:
```bash
terraform -chdir=terraform plan -destroy
terraform -chdir=terraform destroy
```
Confirm the reviewed destruction. This deletes the EC2 and root disk; Kubernetes
local DB and lab dashboards on that disk are lost. Confirm AWS resources/billing,
including volumes and public IPs. GitHub and Docker Hub repositories remain.

## Reference documentation
- Flaskr: https://github.com/pallets/flask/tree/main/examples/tutorial
- Flask releases: https://github.com/pallets/flask/releases
- Terraform installation: https://developer.hashicorp.com/terraform/install
- Jenkins Linux: https://www.jenkins.io/doc/book/installing/linux/
- K3s: https://docs.k3s.io/quick-start
- SonarQube: https://docs.sonarsource.com/sonarqube-community-build/try-out-sonarqube
- Selenium Docker: https://github.com/SeleniumHQ/docker-selenium
- Trivy: https://trivy.dev/
- Monitoring chart: https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack

Validation status: configuration files and scripts have been statically checked;
full AWS, Docker, Jenkins and Kubernetes pipeline must be executed on your own
configured lab. GitHub clone was not completed in the assistant environment.
