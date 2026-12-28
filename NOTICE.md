# Project and dependency notices

The package manager installs Beautiful Soup and defusedxml for document parsing and pywin32 on Windows through the MCP SDK. The optional media extra installs Pillow, RapidOCR (ONNX Runtime) and faster-whisper. FFmpeg, ffprobe and speech model weights are supplied separately by the operator. These packages, binaries and models retain their respective terms and are not bundled in this distribution.

WeChat MCP was developed for the jodancain GitHub account as a successor to its WeChatAI project. Earlier public development and contributor history are available in [the original repository](https://github.com/jodancain/wwwwcccccddddd/tree/d7a3da699799ace5b54fbcdf0428ed2061bab928). The public core, workbench and adapter in this repository implement the documented migration interface. Rights to original project code are reserved by the respective authors. This release introduces no blanket license grant for the previous project.

Vue 3 and its runtime packages are distributed under MIT licenses. The built workbench contains their copyright and license texts in `src/wechat_mcp/assets/web/THIRD-PARTY-LICENSES.txt`. The Python MCP SDK is an external MIT-licensed dependency installed by the package manager. Its own dependencies retain their respective licenses. Vite and its Vue plugin are build-time dependencies. ChatLab is credited for its exchange format. Windows-MCP is referenced as an independent project. WeChat and Windows are trademarks of their respective owners. This is an independent project.

Windows installations also depend on comtypes, distributed under the MIT license. The package manager installs this separate dependency. Local model integration uses the Ollama HTTP API and an operator-installed model.
