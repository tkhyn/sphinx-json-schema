import json
import os
import tempfile
from textwrap import dedent
from unittest import TestCase

from sphinx_json_schema.loader import JsonSchemaLoader


class LoaderTestCase(TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def write(self, name, content):
        path = os.path.join(self._tmp.name, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            f.write(dedent(content))
        return path

    def test_local_ref_in_same_file(self):
        # a '#' reference is resolved against the document itself, not
        # against its directory (which used to raise IsADirectoryError)
        path = self.write('schema.json', '''\
            {
              "$defs": {
                "Foo": {
                  "type": "string",
                  "title": "A foo"
                }
              },
              "type": "object",
              "properties": {
                "foo": {"$ref": "#/$defs/Foo"}
              }
            }
            ''')

        schema = JsonSchemaLoader(path).schema

        self.assertEqual(schema['properties']['foo'], {
            '$ref': '#/$defs/Foo',
            'type': 'string',
            'title': 'A foo'
        })

    def test_nested_local_refs_are_expanded(self):
        path = self.write('schema.json', '''\
            {
              "definitions": {
                "Inner": {"type": "integer"},
                "Outer": {
                  "type": "object",
                  "properties": {
                    "inner": {"$ref": "#/definitions/Inner"}
                  }
                }
              },
              "properties": {
                "outer": {"$ref": "#/definitions/Outer"}
              }
            }
            ''')

        schema = JsonSchemaLoader(path).schema

        self.assertEqual(schema['properties']['outer']['properties']['inner'], {
            '$ref': '#/definitions/Inner',
            'type': 'integer'
        })

    def test_self_referencing_local_ref_stops(self):
        path = self.write('schema.json', '''\
            {
              "$defs": {
                "Node": {
                  "type": "object",
                  "properties": {
                    "child": {"$ref": "#/$defs/Node"}
                  }
                }
              },
              "properties": {
                "root": {"$ref": "#/$defs/Node"}
              }
            }
            ''')

        schema = JsonSchemaLoader(path).schema

        node = schema['properties']['root']
        self.assertEqual(node['type'], 'object')
        self.assertEqual(node['properties']['child'], {'$ref': '#/$defs/Node'})

    def test_external_ref_and_pointer(self):
        self.write('other.json', '''\
            {
              "definitions": {
                "Bar": {"type": "boolean"}
              }
            }
            ''')
        path = self.write('schema.json', '''\
            {
              "properties": {
                "bar": {"$ref": "other.json#/definitions/Bar"}
              }
            }
            ''')

        schema = JsonSchemaLoader(path).schema

        self.assertEqual(schema['properties']['bar'], {
            '$ref': 'other.json#/definitions/Bar',
            'type': 'boolean'
        })

    def test_external_file_using_local_ref(self):
        self.write('other.json', '''\
            {
              "definitions": {
                "Bar": {"type": "boolean"}
              },
              "properties": {
                "bar": {"$ref": "#/definitions/Bar"}
              }
            }
            ''')
        path = self.write('schema.json', '''\
            {
              "properties": {
                "nested": {"$ref": "other.json"}
              }
            }
            ''')

        schema = JsonSchemaLoader(path).schema

        self.assertEqual(schema['properties']['nested']['properties']['bar'], {
            '$ref': '#/definitions/Bar',
            'type': 'boolean'
        })

    def test_top_level_pointer(self):
        path = self.write('schema.json', '''\
            {
              "$defs": {
                "Foo": {"type": "string"}
              }
            }
            ''')

        schema = JsonSchemaLoader(path + '#/$defs/Foo').schema

        self.assertEqual(schema, {'type': 'string'})

    def test_combination_keywords_and_key_order(self):
        path = self.write('schema.json', '''\
            {
              "title": "T",
              "type": "object",
              "required": ["A"],
              "allOf": [
                {
                  "required": ["B"],
                  "properties": {"A": {"type": "string"}}
                }
              ]
            }
            ''')

        schema = JsonSchemaLoader(path).schema

        self.assertEqual(list(schema.keys()), ['type', 'required', 'properties', 'title'])
        self.assertEqual(schema['type'], 'object')
        self.assertEqual(schema['required'], ['A', 'B'])
        self.assertEqual(schema['properties'], {'A': {'type': 'string'}})

    def test_inline_json_content(self):
        path = self.write('schema.json', '{}')
        loader = JsonSchemaLoader(path)
        schema = loader.ordered_load('{"title": "T", "type": "object"}')

        self.assertEqual(list(schema.keys()), ['type', 'title'])
        self.assertEqual(schema['type'], 'object')
