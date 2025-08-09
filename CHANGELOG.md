# Changelog

All notable changes to Kanban Wallpaper will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Nothing yet

### Changed
- Nothing yet

### Fixed
- Nothing yet

## [1.0.0] - 2025-01-24

### Added
- Initial release of Kanban Wallpaper
- Desktop wallpaper transformation into interactive Kanban board
- System tray integration for always-accessible task management
- Task management with drag-and-drop support
- Reward image system - reveals as tasks are completed
- Three default categories: To Do, In Progress, Parked Projects
- Urgent task marking with visual indicators
- Import/Export functionality for task backups
- Customizable visual settings (transparency, font size, icon areas)
- Keyboard shortcuts for efficient task management
- Comprehensive security hardening:
  - Input sanitization (Unicode/BiDi protection)
  - Path traversal prevention
  - Memory-safe image processing (50MP/200MB limits)
  - Cryptographically secure task IDs
  - Atomic file operations
  - Windows junction/symlink attack prevention
  - TOCTOU race condition protection
  - JSON decompression bomb detection

### Security
- Implemented complete security audit recommendations
- Protected against all identified attack vectors
- Added checksum verification for import/export integrity

### Technical
- Windows 10/11 compatibility
- Python 3.8+ support
- Pillow for image processing
- pystray for system tray integration

---

## Version History

### Versioning Scheme
We use Semantic Versioning (SemVer):
- **MAJOR.MINOR.PATCH** (e.g., 1.2.3)
- **MAJOR**: Incompatible API changes or major feature overhauls
- **MINOR**: New features, backwards compatible
- **PATCH**: Bug fixes, security patches

### Release Schedule
- **Patches**: As needed for critical bugs or security issues
- **Minor**: Monthly for new features
- **Major**: Annually or for significant changes

[Unreleased]: https://github.com/IgnorePrevious/kanban-wallpaper/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/IgnorePrevious/kanban-wallpaper/releases/tag/v1.0.0