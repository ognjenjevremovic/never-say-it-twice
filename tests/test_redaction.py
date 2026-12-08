from __future__ import annotations

import re

from tests.support import CHECK_SECRET_RE, ProjectTest

# Built at runtime so this file never matches ./check's secret scan.
SECRETS = {
    "anthropic key": "sk-" + "ant-api03-" + "Zx9Kq2Lm8Np4Rs6Tv1Wy3" * 2,
    "github token": "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8",
    "aws id": "AK" + "IA" + "IOSFODNN7EXAMPLE",
    "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "url credentials": "postgres:" + "//admin:" + "s3cretpw@db.internal:5432/app",
    "bearer": "Bear" + "er " + "abcdefghij0123456789ABCDEFGHIJ0123456789",
    "password": "pass" + "word=hunter2",
    "jwt": "ey" + "JhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
    # Shapes ./check matches that once slipped past redaction's bounds (REVIEW-10 M6).
    "long url scheme": "a" * 32 + ":" + "//admin:" + "s3cretlongscheme@db.internal",
    "digit before the scheme": "9postgres:" + "//admin:" + "pw9digitlead@db.internal",
    "long url user": "postgres:" + "//" + "u" * 201 + ":pwlonguser1@db.internal",
    "long url password": "postgres:" + "//admin:" + "longpw" * 34 + "@db.internal",
    "long key label": "-----BEGIN " + "OPENSSH ENCRYPTED " * 3 + "PRIVATE KEY-----",
    "glued bearer": "auth" + "Bearer " + "glued0123456789abcdefGHIJ",
}
# The part of each secret that must never appear in a written file.
VALUES = {
    "anthropic key": "Zx9Kq2Lm8Np4Rs6Tv1Wy3",
    "github token": "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8",
    "aws id": "IOSFODNN7EXAMPLE",
    "private key": "PRIVATE KEY",
    "url credentials": "s3cretpw",
    "bearer": "abcdefghij0123456789ABCDEFGHIJ0123456789",
    "password": "hunter2",
    "jwt": "dozjgNryP4J3jVmNHl0w5N",
    "long url scheme": "s3cretlongscheme",
    "digit before the scheme": "pw9digitlead",
    "long url user": "pwlonguser1",
    "long url password": "longpw" * 34,
    "long key label": "PRIVATE KEY",
    "glued bearer": "glued0123456789abcdefGHIJ",
}


class RedactionTest(ProjectTest):
    def assert_clean(self, name: str):
        for path in self.written_files():
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(CHECK_SECRET_RE, text), f"{name} in {path}")
            self.assertNotIn(VALUES[name], text, f"{name} in {path}")

    def test_secrets_never_reach_a_written_file_and_the_cli_says_so(self):
        for name, secret in SECRETS.items():
            with self.subTest(name):
                r = self.nsit("remember", f"Connect the {name} service with {secret} on staging",
                              "--why", f"ops said {secret}", "--quote", f"use {secret}", "--force-new",
                              env={"NSIT_SESSION_ID": "s1"})
                self.assertEqual(r.code, 0, r)
                self.assertIn("[redacted]", r.out)
                self.assertIn("looked like a secret", r.out)
                self.assertNotIn(VALUES[name], r.out)
                self.assert_clean(name)

    def test_secret_straddling_the_300_character_cap(self):
        for letter, name in zip("xqz", ("github token", "aws id", "anthropic key")):
            fill = f"{letter} " * 144 + "y"  # each secret starts at character 290 and crosses 300
            with self.subTest(name):
                secret = SECRETS[name]
                r = self.nsit("remember", f"{fill} {secret}", "--why", f"{fill} {secret}",
                              "--quote", f"{fill} {secret}", "--by", "Grace",
                              "--force-new")
                self.assertEqual(r.code, 0, r)
                self.assertIn("looked like a secret", r.out)
                prefix = secret[:6]
                for path in self.written_files():
                    self.assertNotIn(prefix, path.read_text(encoding="utf-8"), f"{name} in {path}")
                rule = self.ledger()["rules"][-1]
                self.assertTrue(rule["text"].endswith("[redacted]"), rule["text"][-30:])

    def test_key_value_forms_naming_a_secret(self):
        for text in ("api_key: Abc123xyz", "client_secret=topsecretvalue", "DB_PASSWORD=letmein1",
                     "token: tok-998877", "auth = opensesame", "Authorization: Basic dXNlcjpwYXNz"):
            with self.subTest(text):
                r = self.nsit("remember", f"Staging uses {text}", "--why", "x", "--force-new")
                rule = self.ledger()["rules"][-1]
                value = re.split(r"[:=]\s*", text, maxsplit=1)[1]
                self.assertNotIn(value, rule["text"])
                self.assertIn("[redacted]", rule["text"])
                self.assertIn("looked like a secret", r.out)

    def test_quoted_keys_and_passwords_containing_at(self):
        cases = {
            '{"pass' + 'word": "hunter2x"}': "hunter2x",
            "secret_token: 'zz-top-99'": "zz-top-99",
            "redis:" + "//default:p@ss@w0rd@cache:6379": "w0rd",
            "redis:" + "//:emptyuserpw@cache:6379": "emptyuserpw",
            "amqp:" + "//bunny:pa/ss@w0rd2@mq/vhost": "w0rd2",
        }
        for text, value in cases.items():
            with self.subTest(text):
                self.nsit("remember", f"Use {text}", "--why", "x")
                stored = self.ledger()["rules"][-1]["text"]
                self.assertNotIn(value, stored)
                self.assertIsNone(re.search(CHECK_SECRET_RE, stored))

    def test_quoted_values_of_any_shape(self):
        cases = {
            'pass' + 'word: "it\'s mine ok"': ["it's", "mine ok"],
            "secret = \" spaced value\"": ["spaced value"],
            'api_key="' + "long passphrase " * 16 + '"': ["passphrase"],
            "token=abc\"def123": ["abc", "def123"],
            "pwd: 'no closing quote here": ["closing quote"],
        }
        for text, leaks in cases.items():
            with self.subTest(text):
                self.nsit("remember", f"Use {text}", "--why", "x")
                stored = self.ledger()["rules"][-1]["text"]
                for leak in leaks:
                    self.assertNotIn(leak, stored)
                self.assertIn("[redacted]", stored)

    def test_long_high_entropy_strings(self):
        blob = "q8Xr2Lw9Zt4Mv7Ns1Pk6Hj3Fd5Gb0YcE"  # 32 chars, letters and digits
        hexed = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
        self.nsit("remember", f"Seed {blob} and {hexed}", "--why", "x")
        text = self.ledger()["rules"][0]["text"]
        self.assertNotIn(blob, text)
        self.assertNotIn(hexed, text)

    def test_ordinary_paths_are_left_alone(self):
        paths = [
            "apps/web/src/features/checkout2/PaymentFormV2Container.tsx",
            "backend/app/services/payment_gateway_client_v2/retry_policy_2024.py",
            "packages/design-system/src/components/DataTable2/data-table-pagination3.tsx",
            "src/main/java/com/example/billing/InvoiceRepository2Impl.java",
            "infra/terraform/modules/eks-cluster-v1-28/node_group_autoscaling.tf",
        ]
        for path in paths:
            with self.subTest(path):
                r = self.nsit("remember", f"Keep it in {path}", "--why", "x")
                self.assertEqual(self.ledger()["rules"][-1]["text"], f"Keep it in {path}")
                self.assertNotIn("looked like a secret", r.out)

    def test_random_segment_inside_a_path_is_redacted(self):
        token = "q8Xr2Lw9Zt4Mv7Ns1Pk6Hj3Fd5Gb0YcE"
        self.nsit("remember", f"Uploads go to cdn/{token}/assets", "--why", "x")
        self.assertEqual(self.ledger()["rules"][0]["text"], "Uploads go to cdn/[redacted]/assets")

    def test_uppercase_base32_tokens_are_redacted(self):
        for token in ("JBSWYDPEHPKXPKZXW6YLBMVZGKTFQRSA", "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"):
            with self.subTest(token):
                self.nsit("remember", f"The seed is {token} for now", "--why", "x")
                self.assertNotIn(token, self.ledger()["rules"][-1]["text"])

    def test_session_ids_are_kept(self):
        sid = "51fd966a-2950-4142-8636-2097daa7ea57"
        self.hook("user-prompt-submit", {"session_id": sid, "prompt": "we call customers members"})
        r = self.nsit("remember", f"Call customers members (session {sid})", "--why", "naming",
                      env={"NSIT_SESSION_ID": sid})
        self.assertNotIn("looked like a secret", r.out)
        rule = self.ledger()["rules"][0]
        self.assertEqual(rule["source"]["session"], sid)
        self.assertIn(sid, rule["text"])
        state = next((self.state_dir / "sessions").glob("*.json")).read_text()
        self.assertIn(sid, state)

    def test_a_40_character_hex_sha_stays_redacted(self):
        sha = "3f786850e387550fdab836ed7e6dc881de23001b"
        self.nsit("remember", f"Pin the base image to {sha}", "--why", "x")
        self.assertNotIn(sha, self.ledger()["rules"][0]["text"])

    def test_ordinary_text_is_left_alone(self):
        text = ("Run pnpm test:unit in packages/web-app-frontend/src/components before pushing; "
                "the author: Grace said max_retries=3 on port 5432 with NODE_ENV=production")
        r = self.nsit("remember", text, "--why", "CI runs the same command")
        self.assertEqual(self.ledger()["rules"][0]["text"], text)
        self.assertNotIn("looked like a secret", r.out)


class SecretSaidInWordsTest(ProjectTest):
    """A secret said in plain words ("the password is X") is redacted like `password=X`."""

    VALUE = "Xk7" + "pLm2q"

    def assert_nowhere(self, value: str):
        for path in self.written_files():
            self.assertNotIn(value, path.read_text(encoding="utf-8"), path)

    def test_a_password_in_the_prompt_never_reaches_the_default_quote(self):
        prompt = (f"From now on always use this for deploys: the database password is {self.VALUE} "
                  "because staging needs it")
        self.hook("user-prompt-submit", {"session_id": "sess-1", "prompt": prompt})
        r = self.nsit("remember", "Deploy with the staging DB.", "--why", "reason not given",
                      env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        self.assertIn("password is [redacted]", self.ledger()["rules"][0]["source"]["quote"])
        self.assertIn("password is [redacted]", self.rule_file.read_text(encoding="utf-8"))
        self.assertTrue((self.state_dir / "sessions" / "sess-1.json").is_file())
        self.assert_nowhere(self.VALUE)

    def test_a_dictionary_word_password_in_the_prompt_is_redacted_everywhere(self):
        for n, value in enumerate(("sword" + "fish", "Summer" + "Time", "Let" + "mein")):
            with self.subTest(value):
                sid = f"dict-{n}"
                prompt = (f"From now on always use this for deploys: the database password is {value} "
                          "because staging needs it")
                self.hook("user-prompt-submit", {"session_id": sid, "prompt": prompt})
                r = self.nsit("remember", f"Deploy {n} with the staging DB.", "--why", "reason not given",
                              "--force-new", env={"NSIT_SESSION_ID": sid})
                self.assertEqual(r.code, 0, r)
                self.assertIn("password is [redacted] because", self.ledger()["rules"][-1]["source"]["quote"])
                self.assert_nowhere(value)

    def test_every_secret_word_and_separator(self):
        keys = ("password", "passwd", "pwd", "passphrase", "secret", "token", "api key", "api-key",
                "apikey", "access key", "private key", "client secret", "Password", "API key")
        separators = (" is ", " are ", " was ", ": ", " : ", "=", " = ")
        for n, key in enumerate(keys):
            for m, separator in enumerate(separators):
                value = f"Qz{n}w{m}" + "Rt8v"
                with self.subTest(key=key, separator=separator):
                    self.hook("user-prompt-submit", {"session_id": "sess-1",
                                                     "prompt": f"note that the {key}{separator}{value} for staging"})
                    self.assert_nowhere(value)
                    self.assertIn("[redacted] for staging", self.ledger_path.parent.joinpath(
                        "state", "sessions", "sess-1.json").read_text(encoding="utf-8"))

    def test_ordinary_words_after_other_nouns_are_kept(self):
        text = "The build is green and the cache key is stable; the author is Grace"
        self.nsit("remember", text, "--why", "x")
        self.assertEqual(self.ledger()["rules"][0]["text"], text)


class SaidInWordsKeepsProseTest(ProjectTest):
    """Only a value that looks like a credential is redacted after a secret word, never prose, and never a
    word that merely starts like one (REVIEW-11 N3)."""

    KEPT = [
        "Check that the token is valid before the call",
        "Tell nobody: the secret is out",
        "The secret is that nobody reads the docs.",
        "The access key was revoked.",
        "The tokenizer is slow on long files.",
        "Our secretary is on leave until Friday.",
        "Token is null when the user logs out",
        "The api key: rotate monthly",
        "Passwords are hashed with bcrypt; never store them in plain text.",
        "The API token is valid for one hour, then refresh it.",
        "Secrets are injected by CI; do not commit them.",
        "The session token is short-lived.",
        "Use password reset links, not temporary passwords",
    ]
    REDACTED = {
        "the password is hunter2x for staging": "hunter2x",
        "the token is Xk7pLm2q now": "Xk7pLm2q",
        "the api key: Abc123xyz is old": "Abc123xyz",
        "the secret is 'open sesame' here": "open sesame",
        "the password is Tr0ub4dor&3 on prod": "Tr0ub4dor&3",
        "client secret = s3cr3tval today": "s3cr3tval",
        "the password is SuperSecretPassword today": "SuperSecretPassword",
        "the passphrase is correct-horse-battery-staple today": "correct-horse-battery-staple",
        # "never keep a secret" wins over prose after an explicit is/:/= (REVIEW-12 P1)
        "the password is correcthorsebatterystaple today": "correcthorsebatterystaple",
        "the api key is abc for now": "abc for",
        "the token -> hunter today": "hunter",
        "the secret was Bluebird yesterday": "Bluebird",
    }

    def remember(self, text: str):
        r = self.nsit("remember", text, "--why", "x", "--force-new")
        self.assertEqual(r.code, 0, r)
        return self.ledger()["rules"][-1]["text"], r.out

    def test_prose_after_a_secret_word_is_kept_as_is(self):
        for text in self.KEPT:
            with self.subTest(text):
                stored, out = self.remember(text)
                self.assertEqual(stored, text)
                self.assertNotIn("looked like a secret", out)

    def test_a_credential_after_a_secret_word_is_redacted(self):
        for text, value in self.REDACTED.items():
            with self.subTest(text):
                stored, out = self.remember(text)
                self.assertNotIn(value, stored)
                self.assertIn("[redacted]", stored)
                self.assertIn("looked like a secret", out)

    def test_the_sentence_end_survives_a_redacted_value(self):
        stored, _out = self.remember("The staging password is hunter2x.")
        self.assertEqual(stored, "The staging password is [redacted].")

    def test_a_prompt_scope_in_plain_words_is_accepted(self):
        r = self.nsit("remember", "Refresh the session", "--why", "x", "--when-prompt", "token is expired")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][0]["scope"]["prompts"], ["token is expired"])


class OtherWordingsTest(ProjectTest):
    """More ways to say a password in words (REVIEW-11 N4), with the same credential test as N3."""

    FORMS = [
        "use password {v} for deploys",
        "the password for staging {v} works",
        "password -> {v}",
        "the token => {v}",
        "the password, {v}, is old",
        "login with {v} as the password",
        "tokens were Ab9{n}x, {v}",
        "secrets are {v} and Zq7{n}y",
    ]
    KEPT = [
        "the password for staging is rotated weekly",
        "Log in with SSO as the password manager suggests",
        "Rotate the token, then restart the worker",
        "Tokens were revoked, then reissued",
        "SyntaxError: Unexpected token '=' in config.js",
        "Parse error: unexpected token \"{\" at line 3",
        # name shapes after a bare secret word: kubectl resource names and API versions (REVIEW-12 P3)
        "Inspect it with kubectl get secret app1-tls -o yaml",
        "Check kubectl describe secrets db2-creds first",
        "Use kubectl -n prod get secret app2-tls -o yaml",
        "Clean up with kubectl delete secret old3-token",
        "Use token v1beta1 endpoints only.",
        "Move the token v2alpha3 calls to v1",
        "Keep the secret v1 schema",
    ]

    BARE_REDACTED = {
        "use password hunter22 for deploys": "hunter22",
        "password ADMIN2024 here": "ADMIN2024",
        "the password field1 must be hidden": "field1",  # accepted cost: never keep a secret
        "token abc123def please": "abc123def",
        "use password Hunter22 for deploys": "Hunter22",
        # the kubectl exemption is for `secret NAME` right after the verb, nothing wider
        "kubectl get password hunter22 is wrong": "hunter22",
        "run kubectl logs app; then get token abc123def": "abc123def",
        "kubectl get pods, then get secret zz9top9secret": "zz9top9secret",
        "token v123beta4567 for the call": "v123beta4567",
    }

    def test_a_letter_and_digit_value_after_a_bare_secret_word_is_redacted_in_any_case(self):
        for text, value in self.BARE_REDACTED.items():
            with self.subTest(text):
                self.nsit("remember", text, "--why", "x", "--force-new")
                stored = self.ledger()["rules"][-1]["text"]
                self.assertNotIn(value, stored)
                self.assertIn("[redacted]", stored)

    def test_each_form_never_reaches_a_written_file(self):
        for n, form in enumerate(self.FORMS):
            value = f"Wd{n}k" + "Pq7r"
            with self.subTest(form):
                prompt = "From now on: " + form.format(v=value, n=n)
                self.hook("user-prompt-submit", {"session_id": f"s{n}", "prompt": prompt})
                r = self.nsit("remember", f"Rule {n} for deploys", "--why", "reason not given", "--force-new",
                              env={"NSIT_SESSION_ID": f"s{n}"})
                self.assertEqual(r.code, 0, r)
                extra = f"Ab9{n}x" if "Ab9" in form else f"Zq7{n}y" if "Zq7" in form else value
                for path in self.written_files():
                    text = path.read_text(encoding="utf-8")
                    self.assertNotIn(value, text, path)
                    self.assertNotIn(extra, text, path)

    def test_prose_in_the_same_shapes_is_kept(self):
        for text in self.KEPT:
            with self.subTest(text):
                self.nsit("remember", text, "--why", "x", "--force-new")
                self.assertEqual(self.ledger()["rules"][-1]["text"], text)
