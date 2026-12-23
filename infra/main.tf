terraform {
  required_version = ">= 1.9"
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "4.7.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "docker" {}

variable "environment" {
  type        = string
  description = "staging ou production"
  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "Valeurs acceptees : staging, production."
  }
}

variable "image" {
  type        = string
  description = "Image de l'application, obligatoirement designee par son digest."
  validation {
    # Un tag peut etre deplace vers une autre image, un digest non.
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.image))
    error_message = "L'image doit se terminer par @sha256:<digest>."
  }
}

variable "port" {
  type    = number
  default = 8080
}

locals {
  name   = "coursebox-${var.environment}"
  db_url = "postgresql://coursebox:${random_password.db.result}@db:5432/coursebox"
}

# Secrets generes au deploiement, propres a chaque environnement.
# Ils sont dans le fichier d'etat Terraform, qui n'est jamais versionne (.gitignore).
resource "random_password" "db" {
  length  = 32
  special = false
}

resource "random_password" "session" {
  length  = 64
  special = false
}

resource "docker_network" "front" {
  name = "${local.name}-front"
}

# Reseau interne : la base n'a pas d'acces a Internet et n'est pas exposee.
resource "docker_network" "back" {
  name     = "${local.name}-back"
  internal = true
}

resource "docker_volume" "db" {
  name = "${local.name}-db"
}

resource "docker_image" "db" {
  name         = "postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325"
  keep_locally = true
}

resource "docker_image" "app" {
  name         = var.image
  keep_locally = true
}

resource "docker_container" "db" {
  name         = "${local.name}-db"
  image        = docker_image.db.image_id
  user         = "postgres"
  restart      = "unless-stopped"
  memory       = 256
  wait         = true
  wait_timeout = 90

  env = [
    "POSTGRES_USER=coursebox",
    "POSTGRES_DB=coursebox",
    "POSTGRES_PASSWORD=${random_password.db.result}",
  ]

  security_opts = ["no-new-privileges:true"]
  capabilities {
    drop = ["ALL"]
  }

  volumes {
    volume_name    = docker_volume.db.name
    container_path = "/var/lib/postgresql/data"
  }

  networks_advanced {
    name    = docker_network.back.name
    aliases = ["db"]
  }

  healthcheck {
    test     = ["CMD", "pg_isready", "-h", "127.0.0.1", "-U", "coursebox"]
    interval = "3s"
    timeout  = "3s"
    retries  = 20
  }
}

resource "docker_container" "app" {
  name         = "${local.name}-app"
  image        = docker_image.app.image_id
  restart      = "unless-stopped"
  memory       = 256
  read_only    = true
  wait         = true
  wait_timeout = 90

  env = [
    "DATABASE_URL=${local.db_url}",
    "SECRET_KEY=${random_password.session.result}",
    # Acces en HTTP sur localhost. Mettre "true" derriere un reverse proxy HTTPS.
    "COOKIE_SECURE=false",
  ]

  security_opts = ["no-new-privileges:true"]
  capabilities {
    drop = ["ALL"]
  }
  tmpfs = { "/tmp" = "size=16m" }

  ports {
    internal = 8000
    external = var.port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name = docker_network.front.name
  }
  networks_advanced {
    name = docker_network.back.name
  }

  healthcheck {
    test     = ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
    interval = "3s"
    timeout  = "3s"
    retries  = 20
  }

  depends_on = [docker_container.db]
}

output "url" {
  value = "http://127.0.0.1:${var.port}"
}
