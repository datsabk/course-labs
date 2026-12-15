.PHONY: plan plan-destroy test test-destroy clean

plan:
	terraform -chdir=terraform init -input=false
	terraform -chdir=terraform plan -input=false -out=tfplan
	terraform -chdir=terraform show -json tfplan > plan.json

plan-destroy:
	terraform -chdir=terraform init -input=false
	terraform -chdir=terraform plan -destroy -input=false -out=tfplan-destroy
	terraform -chdir=terraform show -json tfplan-destroy > plan-destroy-live.json

test:
	conftest test plan.json -p policy/terraform

test-destroy:
	conftest test plan-destroy-live.json -p policy/terraform

clean:
	rm -f plan.json plan-destroy-live.json terraform/tfplan terraform/tfplan-destroy
