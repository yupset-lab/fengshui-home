# 发布流程（Releasing）

本项目通过 GitHub Releases 分发 APK；打 `v*` 标签后由 GitHub Actions 自动构建并发布。

## 一次性设置

1. 在 GitHub 新建一个 **Public** 仓库（不要勾选 README / .gitignore / License 模板）。
2. 本地关联并推送：
   ```bash
   git remote add origin https://github.com/<你的账号>/<仓库名>.git
   git push -u origin main
   ```
3. 仓库 **Settings → Actions → General → Workflow permissions** 选择 **Read and write permissions** 并保存
   （`release.yml` 需要创建 Release 的权限）。
4. 仓库 **Settings → Actions → General** 确认允许运行 Actions。

## 发布一个新版本

1. 修改版本号（三处保持一致）：
   - `server/app.py` 的 `VERSION`
   - `android/src/com/fengshui/guide/ApiClient.java` 的 `VERSION`
   - `android/build.sh` 的 `VERSION_NAME` 和 `--version-code`（每次发布 +1）
2. 更新 `CHANGELOG.md`。
3. （可选）本地验证：
   ```bash
   python -m unittest discover -s server/tests -v
   ANDROID_HOME=... JAVA_HOME=<jdk17> ./android/build.sh
   ```
4. 提交并打标签：
   ```bash
   git add -A && git commit -m "release: v0.2.0"
   git tag v0.2.0
   git push origin main --tags
   ```
5. 等待 **Actions → Release APK** 完成；Release 会自动附带：
   - `paikan-v0.2.0.apk`
   - `SHA256SUMS.txt`
   - 自动生成的 release notes（也可在 Release 页面补充说明）。

## 手动发布（如果不想用 Actions）

```bash
JAVA_HOME=<jdk17> ANDROID_HOME=<android-sdk> ./android/build.sh
sha256sum android/build/paikan-v0.2.0.apk
```
然后在 GitHub 仓库 **Releases → Draft a new release**，选择新标签，上传 APK 与校验值即可。

## 发布前检查清单

- [ ] `git status` 中没有 `data/`、`logs/`、`.env`、`android/keystore/`、`android/build/`
- [ ] `git ls-files` 中没有真实家庭视频/转写/截图、个人 IP、姓名、手机号或模型 API Key
- [ ] 新 APK 已在真机上演练过：录制 → 生成 → 换风格 → 设置服务器地址
- [ ] `CHANGELOG.md` 已更新，版本号与 tag 一致
- [ ] 了解 `android/keystore/debug.jks` 是公开的开发签名：GitHub Releases 的 APK 共用它，所以老用户可以直接覆盖安装升级；正式上架应用市场前请换成自己的私密正式密钥（不要提交）
