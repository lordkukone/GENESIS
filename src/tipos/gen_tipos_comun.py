# -*- coding: utf-8 -*-
"""Compatibilidad: la implementacion canonica esta en src/ir/gen_tipos_ir.py."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ir'))
from gen_tipos_ir import *  # noqa: E402,F401,F403
