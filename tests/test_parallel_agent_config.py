"""Exercise the actual embedded TOML migration on supported and custom profiles."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
PARSER = re.search(r"\$script:CompanyProfileParser = @'\n(.*?)\n'@", (ROOT / 'client/Company-ProfileRepair.ps1').read_text(), re.S).group(1)
BASE = '''model="gpt-6.3-astra"
model_provider="OpenAI"
model_reasoning_effort="ultra"
[model_providers.OpenAI]
name="Xingchi"
base_url="https://api.xingchiapi.com/v1"
wire_api="responses"
env_key="OPENAI_API_KEY"
requires_openai_auth=false
request_max_retries=4
stream_max_retries=8
stream_idle_timeout_ms=600000
'''


class AgentConfigTests(unittest.TestCase):
    def migrate(self, text, **values):
        result = subprocess.run([sys.executable, '-I', '-c', PARSER],
            input=json.dumps({'text': text, 'migrate': True, 'managed_auth': True, **values}),
            text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_default_enables_ten_children_without_changing_selected_model(self):
        result = self.migrate(BASE)
        data = tomllib.loads(result['text'])
        self.assertEqual(data['agents']['max_concurrent_threads_per_session'], 10)
        self.assertEqual(data['features']['multi_agent_v2']['max_concurrent_threads_per_session'], 11)
        self.assertTrue(data['features']['multi_agent_v2']['expose_spawn_agent_model_overrides'])
        self.assertEqual((data['model'], data['model_reasoning_effort']), ('gpt-6.3-astra', 'ultra'))
        self.assertNotIn('default_subagent_model', data['agents'])
        self.assertFalse(self.migrate(result['text'])['changed'])

    def test_custom_limits_and_off_switches_remain_authoritative(self):
        fragments = ['[agents]\nmax_concurrent_threads_per_session=2\n',
            '[agents]\nmax_concurrent_threads_per_session=20\n',
            '[agents]\nmax_threads=3\n', '[agents]\nenabled=false\n',
            '[features]\nmulti_agent=false\n', '[features]\nmulti_agent_v2=false\n',
            '[features.multi_agent_v2]\nenabled=false\n',
            '[features.multi_agent_v2]\nmax_concurrent_threads_per_session=25\n']
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                original = BASE + fragment
                result = self.migrate(original)
                self.assertEqual(result['text'], original)
                self.assertFalse(result['changed'])

    def test_commented_quoted_headers_roles_and_multiline_text(self):
        fragment = '''[agents] # operator note
 default_subagent_reasoning_effort="high"
[agents.reader]
description="Read-only mapper"
[features."multi_agent_v2"] # native scheduler
expose_spawn_agent_service_tier=false
[unrelated]
memo="""This is text
[agents]
enabled=false
"""
'''
        for newline in ('\n', '\r\n'):
            original = (BASE + fragment).replace('\n', newline)
            result = self.migrate(original)
            data = tomllib.loads(result['text'])
            self.assertEqual(data['agents']['max_concurrent_threads_per_session'], 10)
            self.assertEqual(data['agents']['default_subagent_reasoning_effort'], 'high')
            self.assertEqual(data['features']['multi_agent_v2']['max_concurrent_threads_per_session'], 11)
            self.assertFalse(data['features']['multi_agent_v2']['expose_spawn_agent_service_tier'])
            self.assertEqual(data['unrelated'], tomllib.loads(original)['unrelated'])
            self.assertFalse(self.migrate(result['text'])['changed'])

    def test_metadata_and_unmanaged_reads_do_not_add_defaults(self):
        for values in ({'migrate': False}, {'managed_auth': False}):
            result = self.migrate(BASE, **values)
            self.assertEqual(result['text'], BASE)
            self.assertFalse(result['changed'])

    def test_inline_and_dotted_custom_forms_stay_valid_and_keep_values(self):
        originals = [
            'agents={enabled=true, max_threads=5}\n' + BASE,
            'agents.default_subagent_reasoning_effort="high"\n' + BASE,
            BASE + '[features]\nmulti_agent_v2=true\n',
            'features={multi_agent_v2={enabled=true,max_concurrent_threads_per_session=30}}\n' + BASE,
        ]
        for original in originals:
            with self.subTest(original=original):
                result = self.migrate(original)
                data = tomllib.loads(result['text'])
                prior = tomllib.loads(original)
                for section in ('agents', 'features'):
                    for key, value in prior.get(section, {}).items():
                        self.assertEqual(data[section][key], value)


if __name__ == '__main__':
    unittest.main()
