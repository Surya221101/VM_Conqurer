"""Try to create one Always Free Ampere A1 VM running Ubuntu 24.04."""
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import oci

SHAPE = "VM.Standard.A1.Flex"
NAME = "free-a1"
SIZES = [(2, 12), (1, 8)]  # (OCPUs, GB RAM), tried in this order
TRIES = 10                 # per size, per run
WAIT = 45                  # seconds between tries
IST = timezone(timedelta(hours=5, minutes=30))


def run_deadline(now=None):
    """When this run should stop: at most 4 hours from now and never after 08:30 IST.
    None means it was started outside 00:30-08:30, so do a single test cycle."""
    now = (now or datetime.now(IST)).astimezone(IST)
    start = now.replace(hour=0, minute=25, second=0, microsecond=0)  # small margin
    end = now.replace(hour=8, minute=30, second=0, microsecond=0)
    return min(now + timedelta(hours=4), end) if start <= now < end else None


def env(key):
    value = os.environ.get(key, "").strip()
    if not value:
        sys.exit(f"Missing GitHub secret: {key}")
    return value


def clean(text):
    """Keep account IDs out of public logs."""
    return re.sub(r"ocid1\.[\w.\-]+", "<ocid>", str(text))


def done(message):
    print(message)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write("done=true\n")
    sys.exit(0)


def has_a1(compute, compartment):
    instances = oci.pagination.list_call_get_all_results(
        compute.list_instances, compartment_id=compartment).data
    return any(i.shape == SHAPE and i.lifecycle_state not in ("TERMINATING", "TERMINATED")
               for i in instances)


def main():
    tenancy = env("OCI_TENANCY_OCID")
    config = {
        "user": env("OCI_USER_OCID"),
        "tenancy": tenancy,
        "fingerprint": env("OCI_FINGERPRINT"),
        "key_content": env("OCI_PRIVATE_KEY"),
        "region": env("OCI_REGION"),
    }
    subnet = env("OCI_SUBNET_OCID")
    ssh_key = env("SSH_PUBLIC_KEY")
    oci.config.validate_config(config)

    once = oci.retry.NoneRetryStrategy()  # one try means one request
    compute = oci.core.ComputeClient(config, retry_strategy=once)
    identity = oci.identity.IdentityClient(config)

    if has_a1(compute, tenancy):
        done("An A1 VM already exists. Nothing to create.")

    domains = [d.name for d in identity.list_availability_domains(tenancy).data]
    images = compute.list_images(
        tenancy, operating_system="Canonical Ubuntu", operating_system_version="24.04",
        shape=SHAPE, sort_by="TIMECREATED", sort_order="DESC").data
    if not images:
        sys.exit("No Ubuntu 24.04 Arm image found in this region.")

    deadline = run_deadline()
    plan = [(size, n) for size in SIZES for n in range(1, TRIES + 1)]
    attempt = 0
    while True:
        if deadline and datetime.now(IST) >= deadline:
            break
        if not deadline and attempt >= len(plan):
            break
        # Never launch without first confirming there is no VM yet.
        try:
            if has_a1(compute, tenancy):
                done("SUCCESS: an A1 VM now exists.")
        except (oci.exceptions.ServiceError, oci.exceptions.RequestException) as e:
            if getattr(e, "status", None) in (401, 403, 404):
                sys.exit(f"Stopped: {e.status} {e.code}: {clean(e.message)}")
            print("Could not check for an existing VM. Waiting.")
            time.sleep(WAIT)
            continue

        (ocpus, memory), n = plan[attempt % len(plan)]
        details = oci.core.models.LaunchInstanceDetails(
            compartment_id=tenancy,
            availability_domain=domains[attempt % len(domains)],
            display_name=NAME,
            shape=SHAPE,
            shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
                ocpus=ocpus, memory_in_gbs=memory),
            source_details=oci.core.models.InstanceSourceViaImageDetails(
                image_id=images[0].id, boot_volume_size_in_gbs=50),
            create_vnic_details=oci.core.models.CreateVnicDetails(
                subnet_id=subnet, assign_public_ip=True),
            metadata={"ssh_authorized_keys": ssh_key},
        )
        attempt += 1
        label = f"{datetime.now(IST):%H:%M} {ocpus} OCPU / {memory} GB, try {n}/{TRIES}"
        pause = WAIT
        try:
            compute.launch_instance(details)
            done(f"SUCCESS: VM requested ({label}). Check the Oracle console.")
        except oci.exceptions.ServiceError as e:
            if "out of host capacity" in str(e.message).lower():
                print(f"{label}: out of capacity", flush=True)
            elif e.status == 429:
                print(f"{label}: rate limited, slowing down", flush=True)
                pause = 120
            elif e.status >= 500:
                print(f"{label}: Oracle server error {e.status}", flush=True)
            else:  # bad key, wrong OCID, limit exceeded: retrying will not help
                sys.exit(f"Stopped: {e.status} {e.code}: {clean(e.message)}")
        except oci.exceptions.RequestException as e:
            print(f"{label}: network error: {clean(e)}", flush=True)
        time.sleep(pause)

    print(f"No capacity after {attempt} tries. The next run will try again.")


if __name__ == "__main__":
    main()
