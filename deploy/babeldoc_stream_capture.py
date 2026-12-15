"""Adapt BabelDOC 0.7.1's existing streaming IR writer for stage captures."""

from pathlib import Path


def replace(path, old, new, *, count=1):
    file = Path(path)
    source = file.read_text(encoding="utf-8")
    if source.count(old) != count:
        raise SystemExit(f"Unexpected BabelDOC 0.7.1 source at {file}")
    file.write_text(source.replace(old, new), encoding="utf-8")


core = "rust/ir_core/src/lib.rs"
replace(
    core,
    """    pub fn write_artifact<W: std::io::Write>(&self, out: &mut W) -> Result<(), AccessError> {
        let mut dump = DumpContext::new(self);
""",
    """    pub fn write_artifact<W: std::io::Write>(&self, out: &mut W) -> Result<(), AccessError> {
        self.write_artifact_with_options(out, true)
    }

    // Stage captures preserve the stored BaseOperations encoding used by artifact().
    pub fn write_capture_artifact<W: std::io::Write>(&self, out: &mut W) -> Result<(), AccessError> {
        self.write_artifact_with_options(out, false)
    }

    fn write_artifact_with_options<W: std::io::Write>(
        &self, out: &mut W, decode_operations: bool,
    ) -> Result<(), AccessError> {
        let mut dump = DumpContext::new(self);
        dump.decode_operations = decode_operations;
""",
)
replace(core, "    discovering: bool,\n", "    discovering: bool,\n    decode_operations: bool,\n")
replace(core, "            discovering: false,\n", "            discovering: false,\n            decode_operations: true,\n")
replace(
    "scripts/il_rust_m.py",
    "let value=decode_base_operations(&n.value)?;serde_json::to_writer(&mut *out,&value)",
    "let value=if d.decode_operations { decode_base_operations(&n.value)? } else { n.value.clone() };"
    "serde_json::to_writer(&mut *out,&value)",
    count=2,
)

bridge = "rust/p2_bridge/src/m_transfer.rs"
replace(
    bridge,
    """    let artifact = document
        .artifact()
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let mut bytes = serde_json::to_vec_pretty(&artifact)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    bytes.push(b'\\n');
""",
    "",
)
replace(
    bridge,
    """    encoder.write_all(&bytes).map_err(|error| {
        PyOSError::new_err(format!("failed to compress stage capture: {error}"))
    })?;
""",
    """    {
        let mut writer = std::io::BufWriter::with_capacity(64 * 1024, &mut encoder);
        document.write_capture_artifact(&mut writer).map_err(|error| {
            PyOSError::new_err(format!("failed to write stage capture: {error}"))
        })?;
        writer.write_all(b"\\n").and_then(|_| writer.flush()).map_err(|error| {
            PyOSError::new_err(format!("failed to compress stage capture: {error}"))
        })?;
    }
""",
)

