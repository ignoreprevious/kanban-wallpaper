# <p align="center">🎯 Kanban Wallpaper</p>

<p align="center">
  <strong>Transform your desktop wallpaper into a productivity-boosting Kanban board!</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Weaponized-Procrastination-FF6B6B?style=for-the-badge&labelColor=4ECDC4" alt="Banner">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-1.0.0-00b4d8?style=flat-square">
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0077b6?style=flat-square">
  <img src="https://img.shields.io/badge/python-3.8+-90e0ef?style=flat-square">
  <img src="https://img.shields.io/badge/license-GPL%20v3-caf0f8?style=flat-square">
  <img src="https://img.shields.io/github/downloads/IgnorePrevious/kanban-wallpaper/total?style=flat-square&color=45B7D1">
  <img src="https://img.shields.io/github/stars/IgnorePrevious/kanban-wallpaper?style=flat-square&color=FFA07A">
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#installation">Installation</a> •
  <a href="#license">License</a>
</p>

<strong>Desktop wallpaper that guilt-trips you into productivity.</strong>
<br><br>
Your beautiful wallpaper is held hostage until you do your work: your tasks literally block the wallpaper until you complete them.
<br><br>
It began as psychological warfare against my own procrastination. Now it can be yours too!
<br><br>
<strong>Tasks you can't ignore are tasks that get done.</strong>
<br><br>


<table>
<tr>
<td align="center" width="33%">
<h3>🙈 The Problem</h3>
<em>Todo apps hidden in tabs you never open</em>
</td>
<td align="center" width="33%">
<h3>💡 The Solution</h3>
<em>Put tasks where you can't ignore them</em>
</td>
<td align="center" width="33%">
<h3>🎯 The Result</h3>
<em>Actually doing your tasks</em>
</td>
</tr>
</table>


<h2 id="features">Features</h2></a>

<table>
<tr>
<td width="50%" valign="top">

<h3>Core Features</h3>
<ul>
<li> <strong>Reward System</strong> - Your wallpaper reveals as you complete tasks</li>
<li> <strong>Drag & Drop</strong> - Move tasks between columns naturally</li>
<li> <strong>Keyboard Shortcuts</strong> - `←→` to move, `Delete` to remove</li>
<li> <strong>Export/Backup</strong> - Never lose your precious procrastination list</li>
</ul>

</td>
<td width="50%" valign="top">

<h3>Security First</h3>
<ul>
<li> Input sanitization (Unicode/BiDi protection)</li>
<li> Memory-safe operations (50MP/200MB limits)</li>
<li> Path traversal prevention</li>
<li> Atomic file operations</li>
</ul>
</td>
</tr>
</table>

<details>
<summary><b>All Features (Click to expand)</b></summary>
<ul>
<li> <strong>System Tray Integration</strong> - Always accessible, never in the way</li>
<li> <strong>Three Default Categories</strong> - To Do, In Progress, Parked Projects</li>
<li> <strong>Urgent Task Marking</strong> - Red borders for tasks you absolutely cannot ignore</li>
<li> <strong>Import/Export</strong> - Backup your tasks or move them between computers</li>
<li> <strong>Customizable Visuals</strong> - Transparency, font size, desktop icon positioning</li>
<li> <strong>Task Coverage Calculation</strong> - More tasks = less wallpaper visible</li>
<li> <strong>Windows Junction/Symlink Protection</strong> - Because security matters</li>
<li> <strong>JSON Integrity Checking</strong> - Tamper-proof exports with checksums</li>
</ul>
</details>


<h2 id="installation">Installation</h2>

<img src="https://img.shields.io/badge/Option%201-Download%20Release-00b4d8?style=for-the-badge&labelColor=0077b6" height="28">
<br><br>
1. Download from: https://github.com/IgnorePrevious/kanban-wallpaper/releases/latest<br>
2. Run KanbanWallpaper.exe<br>
3. Look for the icon in your system tray<br>
4. Right-click → Task Manager<br>
<br>
<img src="https://img.shields.io/badge/Option%202-Run%20from%20Source-4ECDC4?style=for-the-badge&labelColor=45B7D1" height="28">
<br><br>
# Clone the repository<br>
git clone https://github.com/IgnorePrevious/kanban-wallpaper.git<br>
cd kanban-wallpaper<br>
<br>
# Install dependencies<br>
pip install -r requirements.txt<br>
<br>
# Run the application<br>
python kanban_wallpaper.py<br>
<br>
<br>
<img src="https://img.shields.io/badge/Option%203-Build%20Your%20Own-FF6B6B?style=for-the-badge&labelColor=FFA07A" height="28">
<br><br>
# Install PyInstaller<br>
pip install pyinstaller<br>
<br>
# Build executable<br>
pyinstaller --onefile --windowed --name "KanbanWallpaper" kanban_wallpaper.py<br>
<br>
# Find your exe in dist/<br>


<p align="center">
  <strong>The more tasks you have, the less wallpaper you see!</strong>
</p>

<h2>Contributing</h2>
<br>
Found a bug? Have an idea? Still procrastinating?
<br><br>
<p align="center">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=for-the-badge">
  <img src="https://img.shields.io/badge/Issues-welcome-orange.svg?style=for-the-badge">
  <img src="https://img.shields.io/badge/Procrastinators-especially%20welcome-ff69b4.svg?style=for-the-badge">
</p>

<h2 id="license">License</h2>

<table>
<tr>
<td align="center">
<img src="https://img.shields.io/badge/Open%20Source-GPL%20v3-success?style=for-the-badge">
<br>
<b>Personal Use</b><br>
Free forever!
</td>
<td align="center">
<img src="https://img.shields.io/badge/Commercial%20License-Available-blue?style=for-the-badge">
<br>
<b>Business Use</b><br>
📧 ignoreprevious@protonmail.ch
</td>
</tr>
</table>

See [LICENSE](LICENSE) file for details.

---

<p align="center">
  <b>© 2025 Ignore Previous</b>
  <br>
  <em>Built with procrastination, for procrastinators, by a procrastinator</em>
  <br><br>
  <img src="https://img.shields.io/badge/If%20this%20helped-⭐%20Star%20the%20repo!-FFD700?style=for-the-badge">
  <br><br>
  <img src="https://img.shields.io/badge/Still%20reading%3F-DO%20YOUR%20TASKS!-FF6B6B?style=flat-square">
</p>