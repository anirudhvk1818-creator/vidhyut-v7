import unittest
from services.email_link_sanitizer import sanitize_email_body


class EmailLinkSanitizerTests(unittest.TestCase):
    def test_repairs_reported_github_link(self):
        body = ('Ye link hai VIDHYUT Version 6 ka: '
                '[https://github.com/anirudhvk1818-creator/Vidhyut-V6\\n\\nIs]'
                '(https://github.com/anirudhvk1818-creator/Vidhyut-V6\\n\\nIs) '
                'link par jaakar download kar lo.')
        cleaned = sanitize_email_body(body)
        self.assertIn('https://github.com/anirudhvk1818-creator/Vidhyut-V6', cleaned)
        self.assertNotIn('\\n', cleaned)
        self.assertNotIn('](https://', cleaned)
        self.assertNotIn('Vidhyut-V6Is', cleaned)

    def test_real_newline_in_markdown_destination(self):
        body = '[https://example.com/repo\n\nIs](https://example.com/repo\n\nIs)'
        self.assertEqual(sanitize_email_body(body), 'https://example.com/repo')

    def test_descriptive_markdown_link(self):
        self.assertEqual(sanitize_email_body('[Download here](https://example.com/file) '),
                         'Download here (https://example.com/file) ')

    def test_bare_url_punctuation(self):
        self.assertEqual(sanitize_email_body('See https://example.com/path.'),
                         'See https://example.com/path.')

    def test_malformed_markdown_link_fails_closed(self):
        with self.assertRaises(ValueError):
            sanitize_email_body('[bad link](javascript:alert(1))')

    def test_literal_carriage_return_and_tab_escape_in_destination(self):
        body = '[Repo](https://example.com/repo\\r\\tExtra)'
        self.assertEqual(sanitize_email_body(body), 'Repo (https://example.com/repo)')

    def test_multiple_links_are_normalized_independently(self):
        body = ('[First](https://one.example/a\\nnext) and '
                '[Second](https://two.example/b\\nmore)')
        cleaned = sanitize_email_body(body)
        self.assertEqual(cleaned, 'First (https://one.example/a) and Second (https://two.example/b)')

    def test_http_and_https_urls_preserve_query_and_fragment(self):
        body = '[Docs](https://example.com/path?q=one#part)'
        self.assertEqual(sanitize_email_body(body), 'Docs (https://example.com/path?q=one#part)')


if __name__ == '__main__':
    unittest.main()
