"""
A jsonschema loader / merger
"""

import os
import json
from jsonpointer import resolve_pointer
import requests
from collections import OrderedDict
import re

from .mergers import merge


ORDER = ['$ref', 'description', 'oneOf', 'anyOf', 'type', 'required', 'properties', "dependencies",
         '$xor', '$or']


class JsonSchemaLoader(object):

    def __init__(self, file, content=None):
        self.file = file
        self._base_dir = None

        if content:
            self.schema = self._load_internal(content)
        else:
            filename, pointer = self._splitpointer(file)
            self._base_dir = os.path.dirname(filename)
            self._load_external(filename)
            if pointer:
                self.schema = resolve_pointer(self.schema, pointer)

        self.version = self.schema.pop('$schema', '')
        if self.version:
            try:
                self.version = ' (%s)' % re.match(
                    r'http://json-schema.org/(draft-\d\d)/schema#', self.version
                ).groups()[0]
            except AttributeError:
                self.version = ''

    def _load_internal(self, text):
        if text is None or len(text) == 0:
            raise RuntimeError(
                "json-schema directive requires either filename, http url or inline content"
            )
        self.schema = self.ordered_load('\n'.join(text))

    def _load_external(self, file_or_url):
        if file_or_url.startswith('http'):
            text = requests.get(file_or_url)
            self.schema = self.ordered_load(text.content)
        else:
            # will raise an exception if file is not found
            with open(file_or_url) as file:
                self.schema = self.ordered_load(file)

    def _splitpointer(self, path):
        val = path.split('#', 1)
        if len(val) == 1:
            val.append(None)
        return val

    def ordered_load(self, stream):
        if type(stream) == str:
            raw = json.loads(stream)
        else:
            stream.seek(0)
            raw = json.load(stream)

        return self._expand(raw, raw, ())

    def _ref_base_dir(self):
        if self._base_dir is None:
            try:
                self._base_dir = os.path.dirname(self.file)
            except TypeError:
                self._base_dir = ''
        return self._base_dir

    def _expand(self, node, root, refs):
        """Expand references, merge combination keywords and order keys.

        ``root`` is the raw document that local references (``#/...``) point
        into, and ``refs`` is the chain of local references being expanded so
        that a self-referencing schema stops instead of recursing forever.
        """
        if isinstance(node, list):
            return [self._expand(item, root, refs) for item in node]
        if not isinstance(node, dict):
            return node

        if '$ref' in node:
            value = node['$ref']
            if value.startswith('#'):
                if value in refs:
                    return OrderedDict([('$ref', value)])
                target = resolve_pointer(root, value[1:])
                expanded = self._expand(target, root, refs + (value,))
            else:
                expanded = JsonSchemaLoader(
                    os.path.join(self._ref_base_dir(), value)
                ).schema
            if isinstance(expanded, dict):
                d = {'$ref': value}
                d.update(expanded)
                return self._order(d)
            return expanded

        # creates an ordered dictionary from the input object
        d = {}
        for key, value in node.items():
            if key in ['allOf', 'oneOf', 'anyOf']:
                # value is a list of dictionaries, they should be merged
                for dd in self._expand(value, root, refs):
                    merge(d, dd, key)
            else:
                d[key] = self._expand(value, root, refs)

        return self._order(d)

    @staticmethod
    def _order(d):
        # order the output
        ordered = OrderedDict()
        for k in ORDER:
            try:
                ordered[k] = d[k]
            except KeyError:
                pass

        for k in set(d.keys()).difference(ORDER):
            ordered[k] = d[k]

        return ordered

    def render(self):
        return json.dumps(self.schema, indent=2)
