# BabelDOC 0.7.1 Windows x64 阶段捕获扩展

`_rust_il.pyd` 由 BabelDOC 0.7.1 的 PyPI 源码包编译。使用同版 `maturin 1.15.0`、Visual Studio 2022 Build Tools 和 Rust 的 MSVC 工具链，构建参数为 `--release --features stage-capture --locked`。构建时将 `libz-sys-1.1.31/src/zlib` 加入 MSVC 的 INCLUDE，以供捆绑 FreeType 的编译使用。Python 采用 Windows x64 的 CPython 3.12，扩展 ABI 为 cp310-abi3。

- 官方源码包 SHA-256: `05a27d19e0b02e6afb4ca2946fa6fe7b431658d534628de33afd10d93d888b34`
- 当前原生扩展 SHA-256: `89007406c2eadf9c8f69eca2fce32b503a376bbe59102046b89c538a9b3df1cd`

外部参考 [PyPI BabelDOC 0.7.1](https://pypi.org/project/BabelDOC/0.7.1/) 与 [官方源码](https://github.com/funstory-ai/BabelDOC)。许可证在同目录。扩展仅在本项目网页翻译子进程加载。其余 Python 代码继续由已锁定的同版 BabelDOC 提供。

