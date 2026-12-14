# Parity 测试夹具

本目录下的 `*.json` 是从真实病历导出的完整抽取结果（含患者脱敏身份与病历文本），
属于敏感数据，已加入 `.gitignore`，不会提交到版本库。

需要运行 `ClinicalPersistenceParityTests` 时，请在本地用样例 PDF 重新生成：

```powershell
cd python-service
..\.venv\Scripts\python.exe tools/export_parity_payloads.py --output-dir ..\java-backend\src\test\resources\parity
```

该测试只在设置 `MEDICAL_PARITY_TEST=true` 且连接专用 parity 测试库时执行。
