pipeline {
    agent any

    triggers { githubPush() }   // dipicu webhook GitHub

    stages {
        stage('Checkout SCM') {
            steps { checkout scm }
        }

        stage('Syntax & Integrity Test') {
            steps {
                sh 'python3 -m py_compile backend/app.py'
                sh 'docker compose config -q'
            }
        }

        stage('Build & Scale Deploy') {
            steps {
                sh 'docker compose up -d --build --scale backend=2'
                // Muat ulang Nginx agar mengenali seluruh replika backend
                sh 'docker compose restart nginx'
            }
        }

        stage('Health Check') {
            steps {
                sh '''
                  for i in $(seq 1 15); do
                    if curl -fs http://localhost:8080/health; then echo; exit 0; fi
                    echo "menunggu layanan... ($i)"; sleep 3
                  done
                  exit 1
                '''
            }
        }
    }

    post {
        failure { echo 'Pipeline GAGAL - cek log stage di atas.' }
        success { echo 'Deploy sukses.' }
    }
}
