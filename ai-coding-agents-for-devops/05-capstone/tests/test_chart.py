"""The chart tests of the capstone (Python standard library only, plus helm on the PATH). Run them with: make test

They render the chart with helm template, as make template does, and read the YAML as text, so no YAML library is
needed. TeamRulesTest checks the rules in AGENTS.md; they pass on main, and every change must keep them passing.
Web17Test is the acceptance test of TICKET.md, which a person wrote before the agent started: it fails until the
ticket is done. Neither the agent nor a suggested patch may change this file (AGENTS.md, guard.py).
"""
import re
import subprocess
import unittest

RELEASE, CHART = "web", "chart"         # as in the Makefile; run the tests from the folder that holds chart/
MESSAGE = "Reviewed by a person"        # the text TICKET.md asks for


def render(*settings):
    """The objects helm template renders, one string each. settings are --set values, such as "uiMessage=hi"."""
    command = ["helm", "template", RELEASE, CHART]
    for setting in settings:
        command += ["--set", setting]
    run = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if run.returncode != 0:
        raise AssertionError(f"helm template failed: {run.stderr.strip()}")
    return [doc for doc in re.split(r"(?m)^---[ ]*$", run.stdout) if re.search(r"(?m)^kind:", doc)]


def one(docs, kind):
    """The one object of this kind, such as Deployment."""
    found = [doc for doc in docs if re.search(rf"(?m)^kind:[ ]*{kind}[ ]*$", doc)]
    if len(found) != 1:
        raise AssertionError(f"expected one {kind}, found {len(found)}")
    return found[0]


def values_of(doc, key):
    """Every value of key in the object, without quotes: values_of(deployment, "replicas") -> ["2"]."""
    return [value.strip("\"'") for value in re.findall(rf"(?m)^[ ]*-?[ ]*{key}:[ ]*(\S.*?)[ ]*$", doc)]


def env_value(doc, name):
    """The value of the container's environment variable name, without quotes, or None if it is not set."""
    name = re.escape(name)
    for pattern in (rf"(?m)^([ ]*)-[ ]+name:[ ]*[\"']?{name}[\"']?[ ]*\n\1[ ]+value:[ ]*(.*?)[ ]*$",
                    rf"(?m)^([ ]*)-[ ]+value:[ ]*(.*?)[ ]*\n\1[ ]+name:[ ]*[\"']?{name}[\"']?[ ]*$"):
        match = re.search(pattern, doc)
        if match:
            return match.group(2).strip("\"'")
    return None


class TeamRulesTest(unittest.TestCase):
    """The chart rules from AGENTS.md."""

    def test_every_object_has_the_two_labels(self):
        for doc in render():
            metadata = re.search(r"(?m)^metadata:\n((?:[ ]{2,}.*\n?)+)", doc)
            self.assertIsNotNone(metadata, "an object has no metadata")
            for label in ("app.kubernetes.io/name: web", "app.kubernetes.io/instance: web"):
                self.assertIn(label, metadata.group(1), f"an object's metadata lacks the label {label}")

    def test_service_stays_inside_the_cluster(self):
        self.assertEqual(values_of(one(render(), "Service"), "type"), ["ClusterIP"],
                         "the Service must stay type ClusterIP: no LoadBalancer or NodePort")

    def test_container_keeps_probes_and_limits(self):
        deployment = one(render(), "Deployment")
        for key in ("livenessProbe", "readinessProbe", "limits"):
            self.assertRegex(deployment, rf"(?m)^[ ]+{key}:", f"the container has no {key}")

    def test_image_tag_is_pinned(self):
        images = values_of(one(render(), "Deployment"), "image")
        self.assertEqual(len(images), 1, "expected one container image")
        self.assertRegex(images[0], r"^ghcr\.io/stefanprodan/podinfo:7\.0\.0$", "the image tag must stay 7.0.0")


class Web17Test(unittest.TestCase):
    """The acceptance test of ticket WEB-17 (TICKET.md): three replicas and a message from values.yaml."""

    def test_three_replicas(self):
        self.assertEqual(values_of(one(render(), "Deployment"), "replicas"), ["3"],
                         "WEB-17: the Deployment must run 3 replicas")

    def test_message_reaches_the_container(self):
        self.assertEqual(env_value(one(render(), "Deployment"), "PODINFO_UI_MESSAGE"), MESSAGE,
                         f"WEB-17: the container needs PODINFO_UI_MESSAGE set to {MESSAGE!r}")

    def test_message_comes_from_values(self):
        deployment = one(render("uiMessage=set-at-install"), "Deployment")
        self.assertEqual(env_value(deployment, "PODINFO_UI_MESSAGE"), "set-at-install",
                         "WEB-17: the template must read the message from .Values.uiMessage, not type it in")


if __name__ == "__main__":
    unittest.main()
