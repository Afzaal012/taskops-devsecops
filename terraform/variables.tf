variable "region" {
  type = string
  default = "ap-south-1"
}
variable "instance_type" {
  type = string
  default = "t3.xlarge"
}
variable "admin_cidr" {
  type = string
  description = "Your public IPv4 address followed by /32"
  validation {
    condition = can(cidrnetmask(var.admin_cidr)) && endswith(var.admin_cidr, "/32")
    error_message = "Provide one IPv4 address with a /32 suffix."
  }
}
variable "public_key_path" {
  type = string
  default = "~/.ssh/taskops.pub"
}
