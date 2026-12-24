import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from jp_cn_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Japanese CN', 'Japan CN', 'Japanese Corporate Number', 'Japan Corporate Number', 'houjin bangou', 'jp.cn'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate CN', 'We check corporate number'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```python\nvalidate Japanese CN\n```\n~~~\ncheck jp.cn\n~~~')), (False, False))

    def test_evidence(self):
        for func in ('validate', 'is_valid'):
            for source in (f'import stdnum.jp.cn\nstdnum.jp.cn.{func}(x)', f'import stdnum.jp.cn as c\nc.{func}(x)', f'from stdnum.jp import cn as c\nc.{func}(x)', f'from stdnum.jp.cn import {func} as v\nv(x)'):
                self.assertTrue(evidence(source), source)
        for source in ('validate_jp_cn(x)', 'is_valid_japanese_corporate_number(x)', 'check_houjin_bangou(x)', 'verify_japan_cn(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.jp.cn import validate as v\nv = other\nv(x)', 'from stdnum.jp import cn as c\nc = other\nc.validate(x)', 'validate_jp_cn = other\nvalidate_jp_cn(x)', 'broken !', 'from stdnum.jp import cn\ncn.compact(x)', 'from stdnum.jp import cn\ncn.format(x)', 'from stdnum.jp import cn\ncn.calc_check_digit(x)'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.jp.in_', 'stdnum.it.iva', 'stdnum.luhn', 'stdnum.vatin'):
            package, name = module.rsplit('.', 1)
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_jp_cn\nvalidate_jp_cn(x)', f'from {package} import {name} as c\nc.validate(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Japanese CN.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.jp.cn import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'jp_cn_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-jp-cn-validation-claim-false'
            self.assertEqual(run().returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Japanese CN.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.jp.cn import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-jp-cn-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Japanese CN.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 2)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 2)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'jp_cn_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'jp_cn_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)



@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.jp import cn
        for name in ('compact', 'calc_check_digit', 'validate', 'is_valid', 'format'):
            self.assertTrue(callable(getattr(cn, name)))
        for name in ('checksum', 'calc_check_digits', 'info', 'split', 'mask', 'get_type', 'convert', 'to_vat'):
            self.assertFalse(hasattr(cn, name), name)

    def test_compact(self):
        from stdnum.jp import cn
        for value, expected in (('5-8356-7825-6246', '5835678256246'), (' 5 8356 ', '58356'), ('', ''), (' 1.2_+3\t4 ', '1.2_+3\t4'), ('1:2', '1:2'), ('JP5835678256246', 'JP5835678256246'), ('５８３５６７８２５６２４６', '5835678256246'), ('\n123\n', '123')):
            self.assertEqual(cn.compact(value), expected)

    def test_format_and_check_digit(self):
        from stdnum.jp import cn
        for value, expected in (('5835678256246', '5-8356-7825-6246'), ('2835678256246', '2-8356-7825-6246'), ('abcdefghijklm', 'a-bcde-fghi-jklm'), ('123', '1-23--'), ('58356782562460', '5-8356-7825-6246')):
            self.assertEqual(cn.format(value), expected)
        with self.assertRaises(IndexError):
            cn.format('')
        for value, expected in (('835678256246', '5'), ('000000000000', '9'), ('', '9')):
            self.assertEqual(cn.calc_check_digit(value), expected)

    def test_valid_and_errors(self):
        from stdnum.jp import cn
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidChecksum
        for value, expected in (('5835678256246', '5835678256246'), ('5-8356-7825-6246', '5835678256246'), ('9000000000000', '9000000000000'), ('５８３５６７８２５６２４６', '5835678256246')):
            self.assertEqual(cn.validate(value), expected)
            self.assertTrue(cn.is_valid(value))
        for error, values in ((InvalidLength, ('', ' ', '123', '583567825624', '58356782562460', '5835.678256246')), (InvalidFormat, ('583567825624A', 'ABCDEFGHIJKLM')), (InvalidChecksum, ('2835678256246', '0835678256246', '0000000000000'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        cn.validate(value)
                    self.assertFalse(cn.is_valid(value))
