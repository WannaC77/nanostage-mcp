# Contributing

Thank you for helping keep `nanostage-mcp` lean, physically faithful, and easy to maintain!

## Design Principles

1. **Zero heavy host dependencies**: The MCP server venv requires only `mcp` and `pillow` (NumPy/SciPy stay inside Blender's bundled Python if needed).
2. **Accurate geometry first**: Density readouts, cutaway geometry, and drug packing must satisfy measurable geometric invariants.
3. **Cross-platform paths**: Never hardcode personal paths; honor `BLENDER_EXE` and `NANOSTAGE_MCP_WORKDIR`.

## Local Verification

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

When Blender 4.2–4.5 is installed locally, Blender integration tests run automatically.
