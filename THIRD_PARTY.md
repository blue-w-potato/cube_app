# 第三方授權標示

本專案採用 [GPLv3](LICENSE)。以下是用到的其他人的成果；各自的授權全文放在執行檔的 `licenses/` 資料夾。

## 參考的程式

| 專案 | 用在哪裡 | 授權 |
|---|---|---|
| [cstimer](https://github.com/cs0x7f/cstimer) | `sources/moyu_protocol.py`：威龍 WCU_MY32 的金鑰常數、加解密方式與封包格式，取自 `moyu32cube.js`，以 Python 重新撰寫 | GPLv3 |
| [smartcube-web-bluetooth](https://github.com/poliva/smartcube-web-bluetooth) | `sources/moyu_protocol.py`：陀螺儀封包（種類 171）的格式；`tools/gyro_probe.py`：開啟陀螺儀的指令。取自 `moyu32.ts`，以 Python 重新撰寫 | [MIT](tools/licenses/smartcube-web-bluetooth.txt) |

## 放在專案內的程式

| 專案 | 位置 | 授權 |
|---|---|---|
| [Three.js](https://threejs.org/) 0.188.0 | `ui/web/vendor/three/` | [MIT](ui/web/vendor/three/LICENSE) |

## 執行檔內附的套件

| 套件 | 版本 | 授權 |
|---|---|---|
| [Python](https://www.python.org/) | 3.14 | PSF License（授權檔內也列出它附帶的 OpenSSL 等元件） |
| [bleak](https://github.com/hbldh/bleak) | 3.1.0 | MIT |
| [bottle](https://bottlepy.org/) | 0.13.5 | MIT |
| [cffi](https://cffi.readthedocs.io/) | 2.1.1 | MIT-0 |
| [clr_loader](https://github.com/pythonnet/clr-loader) | 0.3.1 | MIT |
| [proxy_tools](https://github.com/jtushman/proxy_tools) | 0.1.0 | MIT（套件宣告；發行檔內沒有附授權全文） |
| [pycparser](https://github.com/eliben/pycparser) | 3.12 | BSD-3-Clause |
| [pycryptodome](https://www.pycryptodome.org/) | 4.8.0 | BSD-2-Clause、Unlicense、MIT |
| [pythonnet](https://pythonnet.github.io/) | 3.2.1 | MIT |
| [pywebview](https://pywebview.flowrl.com/) | 6.2.1 | BSD-3-Clause |
| [typing_extensions](https://github.com/python/typing_extensions) | 4.16.0 | PSF-2.0 |
| [winrt-runtime](https://pywinrt.readthedocs.io/) | 4.2.1 | MIT |
| winrt-Windows.Devices.Bluetooth、winrt-Windows.Devices.Bluetooth.Advertisement、winrt-Windows.Devices.Bluetooth.GenericAttributeProfile、winrt-Windows.Devices.Enumeration、winrt-Windows.Devices.Radios、winrt-Windows.Foundation、winrt-Windows.Foundation.Collections、winrt-Windows.Storage.Streams | 10.0.28000.3231 | MIT |
| [Microsoft WebView2 SDK](https://www.nuget.org/packages/Microsoft.Web.WebView2/) | 隨 pywebview 附帶 | [BSD 式條款](tools/licenses/WebView2.txt) |

執行檔以 [PyInstaller](https://pyinstaller.org/) 6.22.3 打包。它採用 GPLv2 以上版本，並附有例外條款，允許打包出來的程式使用其他授權。
