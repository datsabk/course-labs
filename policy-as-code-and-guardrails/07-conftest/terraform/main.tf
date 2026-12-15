# Compliant resource: has required tags, private access, approved size
resource "null_resource" "web_app" {
  triggers = {
    owner         = "platform"
    environment   = "dev"
    public_access = "false"
    size          = "small"
    protected     = "false"
  }
}

# Intentionally untagged: missing owner and environment triggers
resource "null_resource" "untagged_worker" {
  triggers = {
    public_access = "false"
    size          = "small"
    protected     = "false"
  }
}

# Intentionally violates public exposure and approved size rules
resource "null_resource" "open_cache" {
  triggers = {
    owner         = "platform"
    environment   = "dev"
    public_access = "true"
    size          = "xlarge"
    protected     = "false"
  }
}

# Local file generated without cloud credentials
resource "local_file" "inventory" {
  filename = "${path.module}/inventory.txt"
  content  = "web_app, untagged_worker, open_cache\n"
}
