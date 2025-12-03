#!/usr/bin/env python3
"""
出货记录管理系统 - GUI版本（增强版）
新增功能：
1. 可修改数据目录位置
2. 添加记录时必填项验证
3. 备注可添加图片文件
4. 备份天数可设置为永久
5. 编辑已有记录功能
6. 修复源代码更新功能
7. 修复备份窗口问题
8. 增加备份删除功能
"""

import sys
import os
import json
import shutil
import csv
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
# import base64
import zipfile
import tarfile
import subprocess

# PyQt5 相关导入
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                            QHBoxLayout, QLabel, QLineEdit, QPushButton, 
                            QTableWidget, QTableWidgetItem, QTabWidget,
                            QMessageBox, QFileDialog, QGroupBox, QGridLayout,
                            QDateEdit, QComboBox, QTextEdit, QHeaderView,
                            QProgressBar, QStatusBar, QMenuBar, QMenu, QAction,
                            QDialog, QDialogButtonBox, QFormLayout, QSpinBox, QSlider,
                            QCheckBox, QSplitter, QTreeWidget, QTreeWidgetItem,
                            QListWidget, QListWidgetItem, QRadioButton, QButtonGroup,
                            QScrollArea, QFrame, QInputDialog)
from PyQt5.QtCore import Qt, QDate, QTimer, pyqtSignal, QThread, QSize, QSettings
from PyQt5.QtGui import QFont, QIcon, QPixmap, QPalette, QColor, QBrush, QImage

class WorkerThread(QThread):
    """工作线程，用于执行耗时操作"""
    progress = pyqtSignal(int)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    
    def __init__(self, func, *args, **kwargs):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs
    
    def run(self):
        try:
            result = self.func(*self.args, **self.kwargs)
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))

class ShipmentRecordSystem:
    """出货记录管理系统的核心逻辑"""
    
    def __init__(self, config_file=None):
        """初始化系统"""
        # 配置文件路径
        if config_file is None:
            self.config_file = Path.home() / ".shipment_manager" / "config.json"
        else:
            self.config_file = Path(config_file)
        
        # 确保配置目录存在
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        
        # 加载配置
        self.config = self._load_config()
        
        # 设置数据目录
        if 'data_dir' in self.config:
            self.base_path = Path(self.config['data_dir'])
        else:
            # 默认数据目录
            self.base_path = Path.home() / "Documents" / "ShipmentManager"
            self.config['data_dir'] = str(self.base_path)
        
        # 确保数据目录存在
        self.base_path.mkdir(parents=True, exist_ok=True)
        
        self.metadata_file = self.base_path / "shipment_data.json"
        
        # 加载或初始化元数据
        self.records = self._load_records()
        
        # 保存配置
        self._save_config()
    
    def _load_config(self):
        """加载配置文件"""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def _save_config(self):
        """保存配置文件"""
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
    
    def set_data_dir(self, new_dir):
        """设置新的数据目录"""
        new_path = Path(new_dir)
        
        # 验证新目录
        if not new_path.exists():
            try:
                new_path.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                raise ValueError(f"无法创建目录: {str(e)}")
        
        # 检查是否有写入权限
        try:
            test_file = new_path / "test_write.tmp"
            test_file.touch()
            test_file.unlink()
        except Exception as e:
            raise ValueError(f"目录不可写入: {str(e)}")
        
        # 如果旧目录存在数据，询问是否迁移
        old_path = self.base_path
        if old_path.exists() and old_path != new_path:
            # 检查是否有数据文件
            if (old_path / "shipment_data.json").exists():
                # 这里可以添加数据迁移逻辑
                # 目前只是更新配置，不迁移数据
                pass
        
        # 更新配置
        self.config['data_dir'] = str(new_path)
        self.base_path = new_path
        self.metadata_file = self.base_path / "shipment_data.json"
        
        # 重新加载记录
        self.records = self._load_records()
        
        # 保存配置
        self._save_config()
        
        return True
    
    def _load_records(self):
        """加载记录数据"""
        if self.metadata_file.exists():
            try:
                with open(self.metadata_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return []
        return []
    
    def _save_records(self):
        """保存记录数据"""
        with open(self.metadata_file, 'w', encoding='utf-8') as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def add_record(self, company, product, version, mainboard_path, panel_path=None, date=None, notes="", images=None):
        """添加出货记录"""
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        
        # 验证日期格式
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("日期格式错误，请使用 YYYY-MM-DD 格式")
        
        # 创建唯一的文件夹名称
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        folder_name = f"{company}_{product}_v{version}_{date}_{timestamp}"
        folder_name = "".join(c for c in folder_name if c.isalnum() or c in "._- ")
        folder_name = folder_name.replace(" ", "_")
        
        # 创建子文件夹
        subfolder_path = self.base_path / folder_name
        subfolder_path.mkdir(exist_ok=True)
        
        # 处理主板源代码
        mainboard_path_obj = Path(mainboard_path)
        if not mainboard_path_obj.exists():
            raise FileNotFoundError(f"主板源代码路径不存在: {mainboard_path}")
        
        # 创建主板源代码目录
        mainboard_dir = subfolder_path / "mainboard"
        mainboard_dir.mkdir(exist_ok=True)
        
        if mainboard_path_obj.is_file():
            # 复制单个文件
            dest_file = mainboard_dir / mainboard_path_obj.name
            # 如果目标文件已存在，先删除
            if dest_file.exists():
                dest_file.unlink()
            shutil.copy2(mainboard_path_obj, dest_file)
            mainboard_dest = str(dest_file.relative_to(self.base_path))
        else:
            # 复制整个目录 - 保持原文件夹名称
            dest_folder = mainboard_dir / mainboard_path_obj.name
            # 如果目标文件夹已存在，先删除
            if dest_folder.exists():
                shutil.rmtree(dest_folder)
            # 复制整个文件夹
            shutil.copytree(mainboard_path_obj, dest_folder, dirs_exist_ok=True)
            mainboard_dest = str(dest_folder.relative_to(self.base_path))
        
        # 处理面板源代码（如果存在）
        panel_dest = ""
        if panel_path and panel_path.strip():
            panel_path_obj = Path(panel_path)
            if panel_path_obj.exists():
                # 创建面板源代码目录
                panel_dir = subfolder_path / "panel"
                panel_dir.mkdir(exist_ok=True)
                
                if panel_path_obj.is_file():
                    # 复制单个文件
                    dest_file = panel_dir / panel_path_obj.name
                    # 如果目标文件已存在，先删除
                    if dest_file.exists():
                        dest_file.unlink()
                    shutil.copy2(panel_path_obj, dest_file)
                    panel_dest = str(dest_file.relative_to(self.base_path))
                else:
                    # 复制整个目录 - 保持原文件夹名称
                    dest_folder = panel_dir / panel_path_obj.name
                    # 如果目标文件夹已存在，先删除
                    if dest_folder.exists():
                        shutil.rmtree(dest_folder)
                    # 复制整个文件夹
                    shutil.copytree(panel_path_obj, dest_folder, dirs_exist_ok=True)
                    panel_dest = str(dest_folder.relative_to(self.base_path))
        
        # 处理图片 - 只处理存在的图片文件
        image_paths = []
        if images:
            # 创建图片目录
            images_dir = subfolder_path / "images"
            images_dir.mkdir(exist_ok=True)
            
            for i, image_path in enumerate(images):
                if image_path and os.path.exists(image_path):
                    # 获取文件扩展名
                    ext = os.path.splitext(image_path)[1]
                    # 生成唯一文件名
                    img_filename = f"image_{i+1:03d}{ext}"
                    img_dest = images_dir / img_filename
                    
                    try:
                        # 如果目标文件已存在，先删除
                        if img_dest.exists():
                            img_dest.unlink()
                        # 复制图片文件
                        shutil.copy2(image_path, img_dest)
                        image_paths.append(str(img_dest.relative_to(self.base_path)))
                    except Exception as e:
                        print(f"警告：无法复制图片文件 {image_path}: {e}")
        
        # 创建记录
        record = {
            "id": len(self.records) + 1,
            "folder_name": folder_name,
            "shipment_date": date,
            "company_name": company,
            "product_name": product,
            "product_version": version,
            "mainboard_path": mainboard_dest,
            "panel_path": panel_dest,
            "notes": notes,
            "images": image_paths,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "folder_path": str(subfolder_path.relative_to(self.base_path)),
            "file_size": self._get_folder_size(subfolder_path)
        }
        
        # 保存记录
        self.records.append(record)
        self._save_records()
        
        # 创建信息文件
        self._create_info_file(subfolder_path, record)
        
        return record
    
    def _get_folder_size(self, folder_path):
        """计算文件夹大小"""
        total_size = 0
        for path, dirs, files in os.walk(folder_path):
            for f in files:
                fp = os.path.join(path, f)
                total_size += os.path.getsize(fp)
        return total_size
    
    def _create_info_file(self, folder_path, record):
        """创建信息文件"""
        # 格式化文件大小
        size_str = self._format_size(record['file_size'])
        
        # 构建图片信息
        image_info = ""
        if record.get('images'):
            image_info = "\n## 图片附件\n"
            for img_path in record['images']:
                image_info += f"- {img_path}\n"
        
        info_content = f"""# 出货记录信息

        ## 基本信息
        - 记录ID: {record['id']}
        - 出货日期: {record['shipment_date']}
        - 公司名称: {record['company_name']}
        - 产品名称: {record['product_name']}
        - 产品版本: {record['product_version']}
        - 创建时间: {record['created_at']}
        - 更新时间: {record['updated_at']}

        ## 文件信息
        - 主板源代码: {record['mainboard_path']}
        - 面板源代码: {record['panel_path'] if record['panel_path'] else '无'}
        - 文件大小: {size_str}
        - 文件夹: {record['folder_path']}

        ## 备注
        {record['notes']}
        {image_info}

        ## 系统信息
        - 数据目录: {self.base_path}
        - 记录总数: {len(self.records)}
        """

        info_file = folder_path / "记录信息.md"
        with open(info_file, 'w', encoding='utf-8') as f:
            f.write(info_content)
    
    def _format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    
    def search_records(self, filters=None):
        """搜索记录"""
        if filters is None:
            filters = {}
        
        results = self.records.copy()
        
        # 应用过滤器
        if filters.get('company'):
            company_filter = filters['company'].lower()
            results = [r for r in results if company_filter in r['company_name'].lower()]
        
        if filters.get('product'):
            product_filter = filters['product'].lower()
            results = [r for r in results if product_filter in r['product_name'].lower()]
        
        if filters.get('version'):
            results = [r for r in results if r['product_version'] == filters['version']]
        
        if filters.get('date'):
            results = [r for r in results if r['shipment_date'] == filters['date']]
        
        if filters.get('start_date') and filters.get('end_date'):
            filtered_results = []
            for r in results:
                record_date = r['shipment_date']
                if record_date >= filters['start_date'] and record_date <= filters['end_date']:
                    filtered_results.append(r)
            results = filtered_results
        
        # 排序
        sort_by = filters.get('sort_by', 'shipment_date')
        reverse = filters.get('sort_order', 'desc') == 'desc'
        
        if sort_by == 'shipment_date':
            results.sort(key=lambda x: x['shipment_date'], reverse=reverse)
        elif sort_by == 'company_name':
            results.sort(key=lambda x: x['company_name'], reverse=reverse)
        elif sort_by == 'product_name':
            results.sort(key=lambda x: x['product_name'], reverse=reverse)
        elif sort_by == 'created_at':
            results.sort(key=lambda x: x['created_at'], reverse=reverse)
        
        return results
    
    def get_statistics(self):
        """获取统计数据"""
        stats = {
            'total_records': len(self.records),
            'total_companies': 0,
            'total_products': 0,
            'total_size': 0,
            'by_company': {},
            'by_product': {},
            'by_month': {},
            'recent_activity': []
        }
        
        if not self.records:
            return stats
        
        # 计算总大小
        stats['total_size'] = sum(r.get('file_size', 0) for r in self.records)
        
        # 按公司统计
        companies = Counter([r['company_name'] for r in self.records])
        stats['by_company'] = dict(companies)
        stats['total_companies'] = len(companies)
        
        # 按产品统计
        products = Counter([r['product_name'] for r in self.records])
        stats['by_product'] = dict(products)
        stats['total_products'] = len(products)
        
        # 按月统计
        months = Counter([r['shipment_date'][:7] for r in self.records])  # YYYY-MM
        stats['by_month'] = dict(months)
        
        # 最近活动（最近10条记录）
        recent = sorted(self.records, key=lambda x: x['created_at'], reverse=True)[:10]
        stats['recent_activity'] = [
            {
                'id': r['id'],
                'date': r['shipment_date'],
                'company': r['company_name'],
                'product': r['product_name'],
                'time': r['created_at']
            }
            for r in recent
        ]
        
        return stats
    
    def get_record_by_id(self, record_id):
        """根据ID获取记录"""
        for record in self.records:
            if record['id'] == record_id:
                return record
        return None
    
    def update_record(self, record_id, updates):
        """更新记录"""
        for i, record in enumerate(self.records):
            if record['id'] == record_id:
                # 获取原记录
                old_record = record.copy()
                
                # 更新记录字段
                for key, value in updates.items():
                    if key in ['company_name', 'product_name', 'product_version', 
                              'shipment_date', 'notes', 'mainboard_path', 'panel_path']:
                        self.records[i][key] = value
                
                # 更新图片路径
                if 'images' in updates:
                    self.records[i]['images'] = updates['images']
                
                # 更新时间和文件大小
                self.records[i]['updated_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                # 更新文件夹大小
                folder_path = self.base_path / self.records[i]['folder_path']
                if folder_path.exists():
                    self.records[i]['file_size'] = self._get_folder_size(folder_path)
                
                # 更新信息文件
                self._update_info_file(folder_path, self.records[i])
                
                # 保存记录
                self._save_records()
                
                return True
        return False
    
    def _update_info_file(self, folder_path, record):
        """更新信息文件"""
        info_file = folder_path / "记录信息.md"
        if info_file.exists():
            self._create_info_file(folder_path, record)
    
    def update_record_files(self, record_id, new_mainboard_path=None, new_panel_path=None, new_images=None):
        """更新记录的文件（源代码和图片）- 修复版：确保复制新文件"""
        record = self.get_record_by_id(record_id)
        if not record:
            # 删除调试信息，改用弹窗提示
            return False
        
        folder_path = self.base_path / record['folder_path']
        updates = {}
        
        # 更新面板源代码 - 修复：确保复制新文件
        if new_panel_path is not None:
            if new_panel_path and os.path.exists(new_panel_path):
                # 删除旧的面板文件夹
                old_panel_dir = folder_path / "panel"
                if old_panel_dir.exists():
                    try:
                        shutil.rmtree(old_panel_dir)
                    except Exception as e:
                        # 不再打印调试信息，错误会在上层处理
                        pass
                
                # 创建新的面板文件夹
                panel_dir = folder_path / "panel"
                panel_dir.mkdir(exist_ok=True)
                
                new_panel_path_obj = Path(new_panel_path)
                if new_panel_path_obj.is_file():
                    dest_file = panel_dir / new_panel_path_obj.name
                    try:
                        # 添加：如果目标文件已存在，先删除
                        if dest_file.exists():
                            dest_file.unlink()
                        shutil.copy2(new_panel_path_obj, dest_file)
                        updates['panel_path'] = str(dest_file.relative_to(self.base_path))
                    except Exception as e:
                        # 如果复制失败，回滚删除文件夹
                        if panel_dir.exists():
                            shutil.rmtree(panel_dir)
                        return False
                else:
                    try:
                        # 保持原文件夹名称
                        dest_folder = panel_dir / new_panel_path_obj.name
                        # 如果目标文件夹已存在，先删除
                        if dest_folder.exists():
                            shutil.rmtree(dest_folder)
                        # 复制整个文件夹
                        shutil.copytree(new_panel_path_obj, dest_folder, dirs_exist_ok=True)
                        updates['panel_path'] = str(dest_folder.relative_to(self.base_path))
                    except Exception as e:
                        # 如果复制失败，回滚删除文件夹
                        if panel_dir.exists():
                            shutil.rmtree(panel_dir)
                        return False
            elif new_panel_path == "":
                # 清空面板路径
                updates['panel_path'] = ""
                # 删除旧的面板文件夹
                old_panel_dir = folder_path / "panel"
                if old_panel_dir.exists():
                    try:
                        shutil.rmtree(old_panel_dir)
                    except Exception as e:
                        # 不再打印调试信息
                        pass
            else:
                return False
        
        # 更新记录
        if updates:
            updates['updated_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            try:
                result = self.update_record(record_id, updates)
                return result
            except Exception as e:
                # 不再打印调试信息，错误会在上层处理
                return False
        
        return False
    
    def delete_record(self, record_id):
        """删除记录"""
        for i, record in enumerate(self.records):
            if record['id'] == record_id:
                # 删除文件夹
                folder_path = self.base_path / record['folder_path']
                if folder_path.exists():
                    try:
                        shutil.rmtree(folder_path)
                    except:
                        pass  # 如果删除失败，继续删除记录
                
                # 从列表中删除
                self.records.pop(i)
                
                # 重新编号
                for j, rec in enumerate(self.records, 1):
                    rec['id'] = j
                
                self._save_records()
                return True
        return False
    
    def export_to_csv(self, output_path):
        """导出为CSV文件"""
        if not self.records:
            return False
        
        # 修正字段名
        fieldnames = ['id', 'shipment_date', 'company_name', 'product_name', 
                    'product_version', 'mainboard_path', 'panel_path', 'notes', 
                    'created_at', 'updated_at', 'folder_path', 'images']
        
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            
            for record in self.records:
                # 只导出指定字段
                row = {field: record.get(field, '') for field in fieldnames}
                # 将图片列表转换为字符串
                if 'images' in row and isinstance(row['images'], list):
                    row['images'] = ';'.join(row['images'])
                writer.writerow(row)
        
        return True
    
    def backup_data(self, backup_dir, keep_days=None):
        """备份数据"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = Path(backup_dir) / f"shipment_backup_{timestamp}"
        backup_path.mkdir(parents=True, exist_ok=True)
        
        # 复制数据目录
        shutil.copytree(self.base_path, backup_path / self.base_path.name)
        
        # 如果不是永久保留，清理旧备份
        if keep_days is not None and keep_days > 0:
            self._cleanup_old_backups(backup_dir, keep_days)
        
        return str(backup_path)
    
    def _cleanup_old_backups(self, backup_dir, keep_days):
        """清理旧备份"""
        backup_path = Path(backup_dir)
        if not backup_path.exists():
            return
        
        cutoff_date = datetime.now() - timedelta(days=keep_days)
        
        for item in backup_path.iterdir():
            if item.is_dir() and item.name.startswith("shipment_backup_"):
                # 尝试从文件夹名解析日期
                try:
                    date_str = item.name.replace("shipment_backup_", "")
                    backup_date = datetime.strptime(date_str[:8], "%Y%m%d")
                    
                    if backup_date < cutoff_date:
                        shutil.rmtree(item)
                        print(f"已清理旧备份: {item.name}")
                except:
                    # 如果解析失败，跳过
                    pass
    
    def get_backup_settings(self):
        """获取备份设置"""
        return self.config.get('backup_settings', {
            'auto_backup': False,
            'backup_dir': str(Path.home() / "Documents" / "ShipmentManager_Backups"),
            'keep_days': 30,
            'keep_forever': False
        })
    
    def save_backup_settings(self, settings):
        """保存备份设置"""
        self.config['backup_settings'] = settings
        self._save_config()
    
    def update_record_complete(self, record_id, company=None, product=None, version=None, 
                           date=None, notes=None, new_mainboard_path=None, 
                           new_panel_path=None, new_images=None):
        """完整更新记录，包括所有字段和文件"""
        record = self.get_record_by_id(record_id)
        if not record:
            return False
        
        # 准备更新字段
        updates = {}
        
        # 更新文本字段
        if company is not None:
            updates['company_name'] = company
        if product is not None:
            updates['product_name'] = product
        if version is not None:
            updates['product_version'] = version
        if date is not None:
            updates['shipment_date'] = date
        if notes is not None:
            updates['notes'] = notes
        
        # 更新文件（如果有）
        file_success = True
        if new_mainboard_path is not None or new_panel_path is not None or new_images is not None:
            # 先更新文件
            file_updates = {}
            if new_mainboard_path is not None:
                file_updates['new_mainboard_path'] = new_mainboard_path
            if new_panel_path is not None:
                file_updates['new_panel_path'] = new_panel_path
            if new_images is not None:
                file_updates['new_images'] = new_images
            
            # 调用文件更新方法
            try:
                file_success = self.update_record_files(record_id, **file_updates)
            except Exception as e:
                file_success = False
        
        # 更新文本字段（如果有关联文件更新，update_record_files也会更新记录）
        if updates and file_success:
            updates['updated_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            try:
                result = self.update_record(record_id, updates)
                return result
            except Exception as e:
                return False
        
        return file_success

    def get_backup_list(self, backup_dir=None):
        """获取备份列表"""
        if backup_dir is None:
            backup_settings = self.get_backup_settings()
            backup_dir = backup_settings.get('backup_dir', '')
        
        if not backup_dir or not os.path.exists(backup_dir):
            return []
        
        backups = []
        backup_path = Path(backup_dir)
        
        for item in backup_path.iterdir():
            if item.is_dir() and item.name.startswith("shipment_backup_"):
                try:
                    # 解析备份时间
                    date_str = item.name.replace("shipment_backup_", "")
                    backup_date = datetime.strptime(date_str[:8], "%Y%m%d")
                    
                    # 计算备份大小
                    backup_size = self._get_folder_size(item)
                    
                    backups.append({
                        'name': item.name,
                        'path': str(item),
                        'date': backup_date,
                        'date_str': backup_date.strftime("%Y-%m-%d"),
                        'size': backup_size,
                        'size_str': self._format_size(backup_size)
                    })
                except:
                    # 如果解析失败，跳过
                    pass
        
        # 按日期倒序排序
        backups.sort(key=lambda x: x['date'], reverse=True)
        return backups
    
    def delete_backup(self, backup_path):
        """删除备份"""
        try:
            if os.path.exists(backup_path):
                shutil.rmtree(backup_path)
                return True
        except Exception as e:
            print(f"删除备份失败: {e}")
        return False

    # ... [保留原有代码不变] ...
    
    def backup_data(self, backup_dir, keep_days=None, compress_type='zip'):
        """备份数据 - 增强版：支持压缩备份
        
        Args:
            backup_dir: 备份目录
            keep_days: 保留天数，None表示永久保留
            compress_type: 压缩类型，支持'zip'或'tar.gz'
        """
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # 根据压缩类型生成文件名
        if compress_type == 'zip':
            backup_filename = f"shipment_backup_{timestamp}.zip"
        elif compress_type == 'tar.gz':
            backup_filename = f"shipment_backup_{timestamp}.tar.gz"
        else:
            backup_filename = f"shipment_backup_{timestamp}.zip"  # 默认zip
        
        backup_path = Path(backup_dir) / backup_filename
        
        try:
            # 创建备份目录
            Path(backup_dir).mkdir(parents=True, exist_ok=True)
            
            # 根据压缩类型进行备份
            if compress_type == 'zip':
                self._create_zip_backup(backup_path)
            elif compress_type == 'tar.gz':
                self._create_targz_backup(backup_path)
            
            # 获取备份文件大小
            backup_size = backup_path.stat().st_size
            
            # 如果不是永久保留，清理旧备份
            if keep_days is not None and keep_days > 0:
                self._cleanup_old_backups(backup_dir, keep_days, compress_type)
            
            return {
                'path': str(backup_path),
                'size': backup_size,
                'type': compress_type,
                'filename': backup_filename
            }
            
        except Exception as e:
            raise Exception(f"备份失败: {str(e)}")
    
    def _create_zip_backup(self, backup_path):
        """创建ZIP格式备份"""
        with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            # 添加元数据文件
            if self.metadata_file.exists():
                zipf.write(self.metadata_file, self.metadata_file.relative_to(self.base_path.parent))
            
            # 添加所有数据文件夹
            for item in self.base_path.rglob('*'):
                if item.is_file():
                    try:
                        # 将文件添加到zip中，保持相对路径结构
                        arcname = item.relative_to(self.base_path.parent)
                        zipf.write(item, arcname)
                    except Exception as e:
                        print(f"警告：无法添加文件到备份: {item}, 错误: {e}")
    
    def _create_targz_backup(self, backup_path):
        """创建tar.gz格式备份"""
        with tarfile.open(backup_path, 'w:gz') as tar:
            # 添加元数据文件
            if self.metadata_file.exists():
                tar.add(self.metadata_file, arcname=self.metadata_file.relative_to(self.base_path.parent))
            
            # 添加所有数据文件夹
            for item in self.base_path.rglob('*'):
                if item.is_file():
                    try:
                        # 将文件添加到tar中，保持相对路径结构
                        arcname = item.relative_to(self.base_path.parent)
                        tar.add(item, arcname=arcname)
                    except Exception as e:
                        print(f"警告：无法添加文件到备份: {item}, 错误: {e}")
    
    def _cleanup_old_backups(self, backup_dir, keep_days, compress_type):
        """清理旧备份文件"""
        backup_path = Path(backup_dir)
        if not backup_path.exists():
            return
        
        cutoff_date = datetime.now() - timedelta(days=keep_days)
        
        # 根据压缩类型设置文件扩展名
        extensions = []
        if compress_type == 'zip':
            extensions = ['.zip']
        elif compress_type == 'tar.gz':
            extensions = ['.tar.gz', '.tgz']
        else:
            extensions = ['.zip', '.tar.gz', '.tgz']  # 默认清理所有支持的格式
        
        for item in backup_path.iterdir():
            if item.is_file():
                # 检查文件扩展名
                if item.suffix.lower() in extensions or item.suffixes[-2:] == ['.tar', '.gz']:
                    # 尝试从文件名解析日期
                    try:
                        # 解析文件名中的日期部分
                        import re
                        match = re.search(r'(\d{8})_(\d{6})', item.name)
                        if match:
                            date_str = match.group(1)
                            backup_date = datetime.strptime(date_str, "%Y%m%d")
                            
                            if backup_date < cutoff_date:
                                item.unlink()
                                print(f"已清理旧备份: {item.name}")
                    except Exception as e:
                        print(f"清理备份时出错 {item.name}: {e}")
    
    def get_backup_settings(self):
        """获取备份设置"""
        default_settings = {
            'auto_backup': False,
            'backup_dir': str(Path.home() / "Documents" / "ShipmentManager_Backups"),
            'keep_days': 30,
            'keep_forever': False,
            'compress_type': 'zip',  # 新增：压缩类型
            'compress_level': 6,     # 新增：压缩级别（1-9）
            'include_images': True,  # 新增：是否包含图片
            'max_backup_size': 1024  # 新增：最大备份大小(MB)
        }
        
        settings = self.config.get('backup_settings', default_settings)
        
        # 确保新增的设置有默认值
        for key, value in default_settings.items():
            if key not in settings:
                settings[key] = value
        
        return settings

class AddRecordDialog(QDialog):
    """添加记录对话框 - 增强版"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("添加出货记录")
        self.setMinimumWidth(600)
        self.setMinimumHeight(600)
        self.selected_images = []
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # 创建滚动区域
        scroll_area = QScrollArea()
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        
        # 表单布局
        form_group = QGroupBox("出货信息（*为必填项）")
        form_layout = QFormLayout()
        
        # 公司名称（必填）
        self.company_edit = QLineEdit()
        self.company_edit.setPlaceholderText("请输入公司名称")
        self.company_edit.textChanged.connect(self.validate_form)
        form_layout.addRow("公司名称*:", self.company_edit)
        
        # 产品名称（必填）
        self.product_edit = QLineEdit()
        self.product_edit.setPlaceholderText("请输入产品名称")
        self.product_edit.textChanged.connect(self.validate_form)
        form_layout.addRow("产品名称*:", self.product_edit)
        
        # 产品版本（必填）
        self.version_edit = QLineEdit()
        self.version_edit.setPlaceholderText("例如: 1.0.0")
        self.version_edit.textChanged.connect(self.validate_form)
        form_layout.addRow("产品版本*:", self.version_edit)
        
        # 出货日期（必填）
        self.date_edit = QDateEdit()
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        form_layout.addRow("出货日期*:", self.date_edit)
        
        # 源代码路径（必填）
        source_layout = QHBoxLayout()
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("选择源代码文件或文件夹")
        self.source_edit.textChanged.connect(self.validate_form)
        self.source_button = QPushButton("浏览...")
        self.source_button.clicked.connect(self.browse_source)
        source_layout.addWidget(self.source_edit)
        source_layout.addWidget(self.source_button)
        form_layout.addRow("源代码路径*:", source_layout)
        
        form_group.setLayout(form_layout)
        scroll_layout.addWidget(form_group)
        
        # 备注和图片区域
        notes_group = QGroupBox("备注和图片附件")
        notes_layout = QVBoxLayout()
        
        # 备注文本
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("可选的备注信息...")
        self.notes_edit.setMaximumHeight(150)
        notes_layout.addWidget(QLabel("备注:"))
        notes_layout.addWidget(self.notes_edit)
        
        # 图片附件
        images_group = QGroupBox("图片附件")
        images_layout = QVBoxLayout()
        
        # 图片列表
        self.images_list = QListWidget()
        self.images_list.setMaximumHeight(100)
        images_layout.addWidget(self.images_list)
        
        # 图片按钮
        image_buttons_layout = QHBoxLayout()
        self.add_image_btn = QPushButton("添加图片")
        self.add_image_btn.clicked.connect(self.add_image)
        self.remove_image_btn = QPushButton("移除选中")
        self.remove_image_btn.clicked.connect(self.remove_selected_image)
        self.clear_images_btn = QPushButton("清空所有")
        self.clear_images_btn.clicked.connect(self.clear_all_images)
        
        image_buttons_layout.addWidget(self.add_image_btn)
        image_buttons_layout.addWidget(self.remove_image_btn)
        image_buttons_layout.addWidget(self.clear_images_btn)
        image_buttons_layout.addStretch()
        
        images_layout.addLayout(image_buttons_layout)
        images_group.setLayout(images_layout)
        notes_layout.addWidget(images_group)
        
        notes_group.setLayout(notes_layout)
        scroll_layout.addWidget(notes_group)
        
        # 表单验证状态
        self.validation_label = QLabel()
        self.validation_label.setStyleSheet("color: red;")
        scroll_layout.addWidget(self.validation_label)
        
        scroll_layout.addStretch()
        
        # 设置滚动区域
        scroll_content.setLayout(scroll_layout)
        scroll_area.setWidget(scroll_content)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        # 按钮
        button_layout = QHBoxLayout()
        self.ok_button = QPushButton("确定")
        self.ok_button.clicked.connect(self.validate_and_accept)
        self.ok_button.setDefault(True)
        self.ok_button.setEnabled(False)  # 初始不可用
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        
        button_layout.addStretch()
        button_layout.addWidget(self.ok_button)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def browse_source(self):
        """浏览源代码路径"""
        # 使用新的选择对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("选择源代码")
        dialog.setModal(True)
        dialog.setMinimumWidth(400)
        
        layout = QVBoxLayout(dialog)
        
        # 选项按钮
        button_layout = QHBoxLayout()
        
        file_button = QPushButton("选择文件")
        folder_button = QPushButton("选择文件夹")
        cancel_button = QPushButton("取消")
        
        button_layout.addWidget(file_button)
        button_layout.addWidget(folder_button)
        button_layout.addWidget(cancel_button)
        
        layout.addLayout(button_layout)
        
        # 连接信号
        def select_file():
            # 设置初始目录为用户上次访问的目录
            current_path = self.source_edit.text()
            if current_path and os.path.exists(current_path):
                if os.path.isfile(current_path):
                    initial_dir = os.path.dirname(current_path)
                else:
                    initial_dir = current_path
            else:
                initial_dir = ""
            
            file_path, _ = QFileDialog.getOpenFileName(
                dialog, "选择源代码文件", 
                initial_dir, 
                "所有文件 (*.*)"
            )
            if file_path:
                self.source_edit.setText(file_path)
                dialog.accept()
        
        def select_folder():
            # 设置初始目录为用户上次访问的目录
            current_path = self.source_edit.text()
            if current_path and os.path.exists(current_path):
                if os.path.isfile(current_path):
                    initial_dir = os.path.dirname(current_path)
                else:
                    initial_dir = current_path
            else:
                initial_dir = ""
            
            folder_path = QFileDialog.getExistingDirectory(
                dialog, "选择源代码文件夹", initial_dir
            )
            if folder_path:
                self.source_edit.setText(folder_path)
                dialog.accept()
        
        file_button.clicked.connect(select_file)
        folder_button.clicked.connect(select_folder)
        cancel_button.clicked.connect(dialog.reject)
        
        dialog.exec_()
    
    def add_image(self):
        """添加图片"""
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "选择图片文件", 
            "", 
            "图片文件 (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        
        for file_path in file_paths:
            if file_path not in self.selected_images:
                self.selected_images.append(file_path)
                file_name = os.path.basename(file_path)
                self.images_list.addItem(file_name)
    
    def remove_selected_image(self):
        """移除选中的图片"""
        selected_items = self.images_list.selectedItems()
        if not selected_items:
            return
        
        for item in selected_items:
            row = self.images_list.row(item)
            self.images_list.takeItem(row)
            if row < len(self.selected_images):
                self.selected_images.pop(row)
    
    def clear_all_images(self):
        """清空所有图片"""
        reply = QMessageBox.question(
            self, "确认清空",
            "确定要清空所有图片吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.selected_images.clear()
            self.images_list.clear()
    
    def validate_form(self):
        """验证表单"""
        errors = []
        
        # 检查必填项
        if not self.company_edit.text().strip():
            errors.append("公司名称")
        
        if not self.product_edit.text().strip():
            errors.append("产品名称")
        
        if not self.version_edit.text().strip():
            errors.append("产品版本")
        
        if not self.source_edit.text().strip():
            errors.append("源代码路径")
        
        # 检查源代码路径是否存在
        source_path = self.source_edit.text().strip()
        if source_path and not os.path.exists(source_path):
            errors.append("源代码路径不存在")
        
        if errors:
            error_text = "请填写以下必填项: " + ", ".join(errors)
            self.validation_label.setText(error_text)
            self.ok_button.setEnabled(False)
        else:
            self.validation_label.setText("")
            self.ok_button.setEnabled(True)
    
    def validate_and_accept(self):
        """验证并接受"""
        # 再次验证
        self.validate_form()
        
        if not self.ok_button.isEnabled():
            QMessageBox.warning(self, "信息不完整", "信息记录不完整，不可进行添加！")
            return
        
        # 检查源代码路径是否存在
        source_path = self.source_edit.text().strip()
        if not os.path.exists(source_path):
            QMessageBox.warning(self, "路径错误", "指定的源代码路径不存在！")
            return
        
        self.accept()
    
    def get_data(self):
        """获取输入的数据"""
        return {
            'company': self.company_edit.text().strip(),
            'product': self.product_edit.text().strip(),
            'version': self.version_edit.text().strip(),
            'date': self.date_edit.date().toString("yyyy-MM-dd"),
            'source_path': self.source_edit.text().strip(),
            'notes': self.notes_edit.toPlainText().strip(),
            'images': self.selected_images.copy()
        }

class EditRecordDialog(QDialog):
    """编辑记录对话框"""
    
    def __init__(self, record, parent=None):
        super().__init__(parent)
        self.record = record
        self.setWindowTitle(f"编辑出货记录 - ID: {record['id']}")
        self.setMinimumWidth(600)
        self.setMinimumHeight(600)
        self.selected_images = []
        self.setup_ui()
        self.load_record_data()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # 创建滚动区域
        scroll_area = QScrollArea()
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        
        # 表单布局
        form_group = QGroupBox("出货信息（*为必填项）")
        form_layout = QFormLayout()
        
        # 记录ID（只读）
        self.id_label = QLabel(str(self.record['id']))
        self.id_label.setStyleSheet("font-weight: bold; color: #2c3e50;")
        form_layout.addRow("记录ID:", self.id_label)
        
        # 公司名称（必填）
        self.company_edit = QLineEdit()
        self.company_edit.setPlaceholderText("请输入公司名称")
        self.company_edit.textChanged.connect(self.validate_form)
        form_layout.addRow("公司名称*:", self.company_edit)
        
        # 产品名称（必填）
        self.product_edit = QLineEdit()
        self.product_edit.setPlaceholderText("请输入产品名称")
        self.product_edit.textChanged.connect(self.validate_form)
        form_layout.addRow("产品名称*:", self.product_edit)
        
        # 产品版本（必填）
        self.version_edit = QLineEdit()
        self.version_edit.setPlaceholderText("例如: 1.0.0")
        self.version_edit.textChanged.connect(self.validate_form)
        form_layout.addRow("产品版本*:", self.version_edit)
        
        # 出货日期（必填）
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        form_layout.addRow("出货日期*:", self.date_edit)
        
        # 主板源代码路径
        mainboard_layout = QHBoxLayout()
        self.mainboard_edit = QLineEdit()
        self.mainboard_edit.setPlaceholderText("主板源代码路径")
        self.mainboard_edit.textChanged.connect(self.validate_form)
        self.mainboard_button = QPushButton("浏览...")
        self.mainboard_button.clicked.connect(lambda: self.browse_source(self.mainboard_edit))
        mainboard_layout.addWidget(self.mainboard_edit)
        mainboard_layout.addWidget(self.mainboard_button)
        form_layout.addRow("主板源代码*:", mainboard_layout)
        
        # 面板源代码路径（可选）
        panel_layout = QHBoxLayout()
        self.panel_edit = QLineEdit()
        self.panel_edit.setPlaceholderText("面板源代码路径（可选）")
        self.panel_button = QPushButton("浏览...")
        self.panel_button.clicked.connect(lambda: self.browse_source(self.panel_edit))
        panel_layout.addWidget(self.panel_edit)
        panel_layout.addWidget(self.panel_button)
        form_layout.addRow("面板源代码:", panel_layout)
        
        form_group.setLayout(form_layout)
        scroll_layout.addWidget(form_group)
        
        # 备注和图片区域
        notes_group = QGroupBox("备注和图片附件")
        notes_layout = QVBoxLayout()
        
        # 备注文本
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("可选的备注信息...")
        self.notes_edit.setMaximumHeight(150)
        notes_layout.addWidget(QLabel("备注:"))
        notes_layout.addWidget(self.notes_edit)
        
        # 图片附件
        images_group = QGroupBox("图片附件")
        images_layout = QVBoxLayout()
        
        # 图片列表
        self.images_list = QListWidget()
        self.images_list.setMaximumHeight(100)
        self.images_list.itemDoubleClicked.connect(self.view_image)
        images_layout.addWidget(self.images_list)
        
        # 图片按钮
        image_buttons_layout = QHBoxLayout()
        self.add_image_btn = QPushButton("添加图片")
        self.add_image_btn.clicked.connect(self.add_image)
        self.remove_image_btn = QPushButton("移除选中")
        self.remove_image_btn.clicked.connect(self.remove_selected_image)
        self.clear_images_btn = QPushButton("清空所有")
        self.clear_images_btn.clicked.connect(self.clear_all_images)
        self.view_image_btn = QPushButton("查看图片")
        self.view_image_btn.clicked.connect(self.view_selected_image)
        
        image_buttons_layout.addWidget(self.add_image_btn)
        image_buttons_layout.addWidget(self.remove_image_btn)
        image_buttons_layout.addWidget(self.clear_images_btn)
        image_buttons_layout.addWidget(self.view_image_btn)
        image_buttons_layout.addStretch()
        
        images_layout.addLayout(image_buttons_layout)
        
        # 当前图片信息
        self.current_images_label = QLabel("当前图片：0张")
        images_layout.addWidget(self.current_images_label)
        
        images_group.setLayout(images_layout)
        notes_layout.addWidget(images_group)
        
        notes_group.setLayout(notes_layout)
        scroll_layout.addWidget(notes_group)
        
        # 信息提示
        info_label = QLabel("注意：修改源代码路径或图片将替换原有文件")
        info_label.setStyleSheet("color: #e74c3c; font-weight: bold; padding: 10px;")
        scroll_layout.addWidget(info_label)
        
        # 表单验证状态
        self.validation_label = QLabel()
        self.validation_label.setStyleSheet("color: red;")
        scroll_layout.addWidget(self.validation_label)
        
        scroll_layout.addStretch()
        
        # 设置滚动区域
        scroll_content.setLayout(scroll_layout)
        scroll_area.setWidget(scroll_content)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        # 按钮
        button_layout = QHBoxLayout()
        self.ok_button = QPushButton("保存修改")
        self.ok_button.clicked.connect(self.validate_and_accept)
        self.ok_button.setDefault(True)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        
        button_layout.addStretch()
        button_layout.addWidget(self.ok_button)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def load_record_data(self):
        """加载记录数据到表单"""
        # 公司名称
        self.company_edit.setText(self.record.get('company_name', ''))
        
        # 产品名称
        self.product_edit.setText(self.record.get('product_name', ''))
        
        # 产品版本
        self.version_edit.setText(self.record.get('product_version', ''))
        
        # 出货日期
        date_str = self.record.get('shipment_date', '')
        if date_str:
            try:
                date = QDate.fromString(date_str, "yyyy-MM-dd")
                self.date_edit.setDate(date)
            except:
                self.date_edit.setDate(QDate.currentDate())
        
        # 主板源代码路径
        mainboard_path = self.record.get('mainboard_path', '')
        if mainboard_path:
            # 转换为绝对路径
            base_path = self.parent().system.base_path if hasattr(self.parent(), 'system') else Path.cwd()
            full_path = base_path / mainboard_path
            if full_path.exists():
                self.mainboard_edit.setText(str(full_path))
            else:
                # 如果文件不存在，只显示路径不设置文本，让用户重新选择
                self.mainboard_edit.setPlaceholderText("原文件不存在，请重新选择")
        
        # 面板源代码路径
        panel_path = self.record.get('panel_path', '')
        if panel_path:
            # 转换为绝对路径
            base_path = self.parent().system.base_path if hasattr(self.parent(), 'system') else Path.cwd()
            full_path = base_path / panel_path
            if full_path.exists():
                self.panel_edit.setText(str(full_path))
            else:
                # 如果文件不存在，只显示路径不设置文本，让用户重新选择
                self.panel_edit.setPlaceholderText("原文件不存在，请重新选择")
        
        # 备注
        self.notes_edit.setPlainText(self.record.get('notes', ''))
        
        # 加载图片列表
        images = self.record.get('images', [])
        self.update_images_list(images)
    
    def update_images_list(self, image_paths):
        """更新图片列表"""
        self.images_list.clear()
        self.selected_images.clear()
        
        for img_path in image_paths:
            # 转换为绝对路径
            base_path = self.parent().system.base_path if hasattr(self.parent(), 'system') else Path.cwd()
            full_path = base_path / img_path
            if full_path.exists():
                self.selected_images.append(str(full_path))
                file_name = os.path.basename(img_path)
                self.images_list.addItem(file_name)
            else:
                # 图片文件不存在，添加到列表中但标记为无效
                item = QListWidgetItem(f"⚠️ {os.path.basename(img_path)} (文件不存在)")
                item.setForeground(QColor("red"))
                self.images_list.addItem(item)
                # 不添加到selected_images中，这样用户需要重新选择
        
        self.current_images_label.setText(f"当前图片：{len(self.selected_images)}张（共{len(image_paths)}个记录）")
    
    def browse_source(self, target_lineedit):
        """浏览源代码路径 - 修复Bug：设置初始目录"""
        # 获取当前路径
        current_path = target_lineedit.text()
        initial_dir = ""
        
        # 如果当前路径存在，使用其父目录作为初始目录
        if current_path and os.path.exists(current_path):
            if os.path.isfile(current_path):
                initial_dir = os.path.dirname(current_path)
            else:
                initial_dir = current_path
        elif current_path:
            # 路径不存在，尝试使用父目录
            dir_path = os.path.dirname(current_path)
            if os.path.exists(dir_path):
                initial_dir = dir_path
        
        # 使用新的选择对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("选择源代码")
        dialog.setModal(True)
        dialog.setMinimumWidth(400)
        
        layout = QVBoxLayout(dialog)
        
        # 选项按钮
        button_layout = QHBoxLayout()
        
        file_button = QPushButton("选择文件")
        folder_button = QPushButton("选择文件夹")
        cancel_button = QPushButton("取消")
        
        button_layout.addWidget(file_button)
        button_layout.addWidget(folder_button)
        button_layout.addWidget(cancel_button)
        
        layout.addLayout(button_layout)
        
        # 连接信号
        def select_file():
            file_path, _ = QFileDialog.getOpenFileName(
                dialog, "选择源代码文件", 
                initial_dir, 
                "所有文件 (*.*)"
            )
            if file_path:
                target_lineedit.setText(file_path)
                dialog.accept()
        
        def select_folder():
            folder_path = QFileDialog.getExistingDirectory(
                dialog, "选择源代码文件夹", initial_dir
            )
            if folder_path:
                target_lineedit.setText(folder_path)
                dialog.accept()
        
        file_button.clicked.connect(select_file)
        folder_button.clicked.connect(select_folder)
        cancel_button.clicked.connect(dialog.reject)
        
        dialog.exec_()
    
    def add_image(self):
        """添加图片"""
        # 设置初始目录为用户上次访问的目录
        initial_dir = ""
        if self.selected_images:
            last_image = self.selected_images[-1]
            if os.path.exists(last_image):
                initial_dir = os.path.dirname(last_image)
        
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "选择图片文件", 
            initial_dir, 
            "图片文件 (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        
        for file_path in file_paths:
            if file_path not in self.selected_images:
                self.selected_images.append(file_path)
                file_name = os.path.basename(file_path)
                self.images_list.addItem(file_name)
        
        self.current_images_label.setText(f"当前图片：{len(self.selected_images)}张")
    
    def remove_selected_image(self):
        """移除选中的图片"""
        selected_items = self.images_list.selectedItems()
        if not selected_items:
            return
        
        for item in selected_items:
            row = self.images_list.row(item)
            item_text = item.text()
            # 检查是否是无效文件标记
            if item_text.startswith("⚠️"):
                # 从列表中移除但不从selected_images中移除，因为它不在selected_images中
                self.images_list.takeItem(row)
            else:
                # 正常图片文件
                self.images_list.takeItem(row)
                # 从selected_images中移除对应的文件路径
                file_name = item_text
                # 找到对应的文件路径
                for i, img_path in enumerate(self.selected_images):
                    if os.path.basename(img_path) == file_name:
                        self.selected_images.pop(i)
                        break
        
        self.current_images_label.setText(f"当前图片：{len(self.selected_images)}张")
    
    def clear_all_images(self):
        """清空所有图片"""
        reply = QMessageBox.question(
            self, "确认清空",
            "确定要清空所有图片吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.selected_images.clear()
            self.images_list.clear()
            self.current_images_label.setText("当前图片：0张")
    
    def view_selected_image(self):
        """查看选中的图片"""
        selected_items = self.images_list.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "提示", "请先选择一张图片")
            return
        
        item = selected_items[0]
        row = self.images_list.row(item)
        item_text = item.text()
        
        # 检查是否是无效文件标记
        if item_text.startswith("⚠️"):
            QMessageBox.warning(self, "无法查看", "图片文件不存在")
            return
        
        # 正常图片文件
        file_name = item_text
        # 找到对应的文件路径
        for i, img_path in enumerate(self.selected_images):
            if os.path.basename(img_path) == file_name:
                self.view_image_path(img_path)
                return
    
    def view_image(self, item):
        """双击查看图片"""
        row = self.images_list.row(item)
        item_text = item.text()
        
        # 检查是否是无效文件标记
        if item_text.startswith("⚠️"):
            QMessageBox.warning(self, "无法查看", "图片文件不存在")
            return
        
        # 正常图片文件
        file_name = item_text
        # 找到对应的文件路径
        for i, img_path in enumerate(self.selected_images):
            if os.path.basename(img_path) == file_name:
                self.view_image_path(img_path)
                return
    
    def view_image_path(self, image_path):
        """查看指定路径的图片"""
        if not os.path.exists(image_path):
            QMessageBox.warning(self, "错误", "图片文件不存在")
            return
        
        try:
            # 创建图片查看对话框
            dialog = QDialog(self)
            dialog.setWindowTitle(f"查看图片 - {os.path.basename(image_path)}")
            dialog.resize(600, 500)
            
            layout = QVBoxLayout()
            
            # 图片显示
            image_label = QLabel()
            pixmap = QPixmap(image_path)
            
            # 缩放图片以适应窗口
            scaled_pixmap = pixmap.scaled(580, 450, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            image_label.setPixmap(scaled_pixmap)
            image_label.setAlignment(Qt.AlignCenter)
            
            # 图片信息
            info_label = QLabel(f"文件: {os.path.basename(image_path)}\n大小: {self._format_size(os.path.getsize(image_path))}")
            info_label.setAlignment(Qt.AlignCenter)
            
            layout.addWidget(image_label)
            layout.addWidget(info_label)
            
            # 按钮
            button_box = QDialogButtonBox(QDialogButtonBox.Close)
            button_box.rejected.connect(dialog.reject)
            layout.addWidget(button_box)
            
            dialog.setLayout(layout)
            dialog.exec_()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"无法加载图片：{str(e)}")
    
    def _format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    
    def validate_form(self):
        """验证表单"""
        errors = []
        
        # 检查必填项
        if not self.company_edit.text().strip():
            errors.append("公司名称")
        
        if not self.product_edit.text().strip():
            errors.append("产品名称")
        
        if not self.version_edit.text().strip():
            errors.append("产品版本")
        
        # 检查主板源代码路径是否存在
        mainboard_path = self.mainboard_edit.text().strip()
        if mainboard_path and not os.path.exists(mainboard_path):
            errors.append("主板源代码路径不存在")
        
        # 检查面板源代码路径是否存在（如果填写了）
        panel_path = self.panel_edit.text().strip()
        if panel_path and not os.path.exists(panel_path):
            errors.append("面板源代码路径不存在")
        
        if errors:
            error_text = "请检查以下项目: " + ", ".join(errors)
            self.validation_label.setText(error_text)
            self.ok_button.setEnabled(False)
        else:
            self.validation_label.setText("")
            self.ok_button.setEnabled(True)
    
    def validate_and_accept(self):
        """验证并接受"""
        # 再次验证
        self.validate_form()
        
        if not self.ok_button.isEnabled():
            QMessageBox.warning(self, "信息不完整", "请填写所有必填项并确保路径正确！")
            return
        
        # 检查是否有修改
        if not self.has_changes():
            reply = QMessageBox.question(
                self, "确认保存",
                "未检测到任何修改，是否仍要保存？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                return
        
        self.accept()
    
    def has_changes(self):
        """检查是否有修改"""
        # 检查文本字段
        if (self.company_edit.text().strip() != self.record.get('company_name', '') or
            self.product_edit.text().strip() != self.record.get('product_name', '') or
            self.version_edit.text().strip() != self.record.get('product_version', '') or
            self.date_edit.date().toString("yyyy-MM-dd") != self.record.get('shipment_date', '') or
            self.notes_edit.toPlainText().strip() != self.record.get('notes', '')):
            return True
        
        # 检查主板源代码路径
        mainboard_path = self.mainboard_edit.text().strip()
        if mainboard_path:
            base_path = self.parent().system.base_path if hasattr(self.parent(), 'system') else Path.cwd()
            record_mainboard_path = self.record.get('mainboard_path', '')
            if record_mainboard_path:
                full_record_path = base_path / record_mainboard_path
                if os.path.exists(full_record_path):
                    # 如果原文件存在，比较路径
                    if mainboard_path != str(full_record_path):
                        return True
                else:
                    # 如果原文件不存在，但用户输入了新路径，也算有修改
                    return True
        
        # 检查面板源代码路径
        panel_path = self.panel_edit.text().strip()
        record_panel_path = self.record.get('panel_path', '')
        
        if panel_path != record_panel_path:
            # 检查是否是路径转换的问题
            if panel_path:
                base_path = self.parent().system.base_path if hasattr(self.parent(), 'system') else Path.cwd()
                if record_panel_path:
                    full_record_path = base_path / record_panel_path
                    if os.path.exists(full_record_path):
                        if panel_path != str(full_record_path):
                            return True
                    else:
                        # 如果原文件不存在，但用户输入了新路径，也算有修改
                        return True
                else:
                    # 原来没有面板源代码，现在有了
                    return True
            elif record_panel_path:
                # 原来有面板源代码，现在清空了
                return True
        
        # 检查图片数量
        original_images = self.record.get('images', [])
        if len(self.selected_images) != len(original_images):
            return True
        
        # 检查图片路径（简单检查）
        # 由于图片可能重新选择，这里只检查数量，不逐个比较路径
        
        return False
    
    def get_data(self):
        """获取输入的数据"""
        return {
            'id': self.record['id'],
            'company': self.company_edit.text().strip(),
            'product': self.product_edit.text().strip(),
            'version': self.version_edit.text().strip(),
            'date': self.date_edit.date().toString("yyyy-MM-dd"),
            'mainboard_path': self.mainboard_edit.text().strip(),
            'panel_path': self.panel_edit.text().strip(),
            'notes': self.notes_edit.toPlainText().strip(),
            'images': self.selected_images.copy()
        }

class ChangeDataDirDialog(QDialog):
    """修改数据目录对话框"""
    
    def __init__(self, current_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle("修改数据目录")
        self.setMinimumWidth(500)
        self.current_dir = current_dir
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # 当前目录信息
        current_group = QGroupBox("当前数据目录")
        current_layout = QVBoxLayout()
        self.current_dir_label = QLabel(self.current_dir)
        self.current_dir_label.setWordWrap(True)
        self.current_dir_label.setStyleSheet("padding: 5px; border: 1px solid #ccc;")
        current_layout.addWidget(self.current_dir_label)
        current_group.setLayout(current_layout)
        layout.addWidget(current_group)
        
        # 新目录选择
        new_group = QGroupBox("选择新数据目录")
        new_layout = QVBoxLayout()
        
        dir_layout = QHBoxLayout()
        self.new_dir_edit = QLineEdit()
        self.new_dir_edit.setPlaceholderText("输入或选择新的数据目录")
        self.browse_btn = QPushButton("浏览...")
        self.browse_btn.clicked.connect(self.browse_directory)
        dir_layout.addWidget(self.new_dir_edit)
        dir_layout.addWidget(self.browse_btn)
        new_layout.addLayout(dir_layout)
        
        # 迁移选项
        self.migrate_checkbox = QCheckBox("迁移现有数据到新目录")
        self.migrate_checkbox.setChecked(True)
        new_layout.addWidget(self.migrate_checkbox)
        
        new_group.setLayout(new_layout)
        layout.addWidget(new_group)
        
        # 警告信息
        warning_label = QLabel("注意：修改数据目录将影响所有记录的数据存储位置。")
        warning_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        layout.addWidget(warning_label)
        
        # 按钮
        button_layout = QHBoxLayout()
        self.ok_button = QPushButton("确定")
        self.ok_button.clicked.connect(self.validate_and_accept)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        
        button_layout.addStretch()
        button_layout.addWidget(self.ok_button)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def browse_directory(self):
        """浏览目录"""
        dir_path = QFileDialog.getExistingDirectory(self, "选择数据目录")
        if dir_path:
            self.new_dir_edit.setText(dir_path)
    
    def validate_and_accept(self):
        """验证并接受"""
        new_dir = self.new_dir_edit.text().strip()
        
        if not new_dir:
            QMessageBox.warning(self, "输入错误", "请输入新的数据目录路径！")
            return
        
        # 检查目录是否有效
        if not os.path.exists(new_dir):
            reply = QMessageBox.question(
                self, "目录不存在",
                f"目录 '{new_dir}' 不存在，是否创建？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )
            
            if reply != QMessageBox.Yes:
                return
        
        self.accept()
    
    def get_data(self):
        """获取输入的数据"""
        return {
            'new_dir': self.new_dir_edit.text().strip(),
            'migrate_data': self.migrate_checkbox.isChecked()
        }

class BackupSettingsDialog(QDialog):
    """备份设置对话框"""
    
    def __init__(self, current_settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("备份设置")
        self.setMinimumWidth(500)
        self.current_settings = current_settings
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # 自动备份设置
        auto_group = QGroupBox("自动备份设置")
        auto_layout = QFormLayout()
        
        self.auto_backup_checkbox = QCheckBox("启用自动备份")
        self.auto_backup_checkbox.setChecked(self.current_settings.get('auto_backup', False))
        auto_layout.addRow(self.auto_backup_checkbox)
        
        auto_group.setLayout(auto_layout)
        layout.addWidget(auto_group)
        
        # 备份目录
        dir_group = QGroupBox("备份目录")
        dir_layout = QVBoxLayout()
        
        dir_edit_layout = QHBoxLayout()
        self.backup_dir_edit = QLineEdit()
        self.backup_dir_edit.setText(self.current_settings.get('backup_dir', ''))
        self.backup_dir_btn = QPushButton("浏览...")
        self.backup_dir_btn.clicked.connect(self.browse_backup_dir)
        dir_edit_layout.addWidget(self.backup_dir_edit)
        dir_edit_layout.addWidget(self.backup_dir_btn)
        dir_layout.addLayout(dir_edit_layout)
        
        dir_group.setLayout(dir_layout)
        layout.addWidget(dir_group)
        
        # 压缩设置
        compress_group = QGroupBox("压缩设置")
        compress_layout = QFormLayout()
        
        # 压缩格式
        self.compress_type_combo = QComboBox()
        self.compress_type_combo.addItems(["ZIP格式 (.zip)", "GZIP压缩格式 (.tar.gz)"])
        compress_type = self.current_settings.get('compress_type', 'zip')
        if compress_type == 'zip':
            self.compress_type_combo.setCurrentIndex(0)
        else:
            self.compress_type_combo.setCurrentIndex(1)
        compress_layout.addRow("压缩格式:", self.compress_type_combo)
        
        # 压缩级别
        self.compress_level_slider = QSlider(Qt.Horizontal)
        self.compress_level_slider.setRange(1, 9)
        self.compress_level_slider.setValue(self.current_settings.get('compress_level', 6))
        self.compress_level_slider.setTickPosition(QSlider.TicksBelow)
        self.compress_level_slider.setTickInterval(1)
        
        compress_level_layout = QHBoxLayout()
        compress_level_layout.addWidget(QLabel("1"))
        compress_level_layout.addWidget(self.compress_level_slider)
        compress_level_layout.addWidget(QLabel("9"))
        self.compress_level_label = QLabel(f"当前: {self.compress_level_slider.value()}")
        compress_level_layout.addWidget(self.compress_level_label)
        
        self.compress_level_slider.valueChanged.connect(
            lambda value: self.compress_level_label.setText(f"当前: {value}")
        )
        
        compress_layout.addRow("压缩级别:", compress_level_layout)
        
        # 是否包含图片
        self.include_images_checkbox = QCheckBox("包含图片文件")
        self.include_images_checkbox.setChecked(self.current_settings.get('include_images', True))
        compress_layout.addRow(self.include_images_checkbox)
        
        compress_group.setLayout(compress_layout)
        layout.addWidget(compress_group)
        
        # 备份保留策略
        retention_group = QGroupBox("备份保留策略")
        retention_layout = QVBoxLayout()
        
        # 永久保留选项
        self.keep_forever_radio = QRadioButton("永久保留所有备份")
        self.keep_days_radio = QRadioButton("保留最近N天的备份")
        self.keep_size_radio = QRadioButton("限制备份总大小")
        
        # 创建按钮组
        retention_radio_group = QButtonGroup()
        retention_radio_group.addButton(self.keep_forever_radio)
        retention_radio_group.addButton(self.keep_days_radio)
        retention_radio_group.addButton(self.keep_size_radio)
        
        # 设置默认选择
        keep_forever = self.current_settings.get('keep_forever', False)
        max_backup_size = self.current_settings.get('max_backup_size', 1024)
        
        if keep_forever:
            self.keep_forever_radio.setChecked(True)
        elif max_backup_size > 0:
            self.keep_size_radio.setChecked(True)
        else:
            self.keep_days_radio.setChecked(True)
        
        retention_layout.addWidget(self.keep_forever_radio)
        
        # 天数设置
        days_layout = QHBoxLayout()
        days_layout.addWidget(self.keep_days_radio)
        self.days_spinbox = QSpinBox()
        self.days_spinbox.setRange(1, 3650)  # 最多10年
        self.days_spinbox.setValue(self.current_settings.get('keep_days', 30))
        self.days_spinbox.setEnabled(self.keep_days_radio.isChecked())
        days_layout.addWidget(self.days_spinbox)
        days_layout.addWidget(QLabel("天"))
        days_layout.addStretch()
        retention_layout.addLayout(days_layout)
        
        # 大小限制设置
        size_layout = QHBoxLayout()
        size_layout.addWidget(self.keep_size_radio)
        self.size_spinbox = QSpinBox()
        self.size_spinbox.setRange(100, 10240)  # 100MB到10GB
        self.size_spinbox.setValue(max_backup_size)
        self.size_spinbox.setSuffix(" MB")
        self.size_spinbox.setEnabled(self.keep_size_radio.isChecked())
        size_layout.addWidget(self.size_spinbox)
        size_layout.addStretch()
        retention_layout.addLayout(size_layout)
        
        # 连接信号
        self.keep_forever_radio.toggled.connect(
            lambda checked: (
                self.days_spinbox.setEnabled(not checked and self.keep_days_radio.isChecked()),
                self.size_spinbox.setEnabled(not checked and self.keep_size_radio.isChecked())
            )
        )
        
        self.keep_days_radio.toggled.connect(
            lambda checked: (
                self.days_spinbox.setEnabled(checked),
                self.size_spinbox.setEnabled(not checked and self.keep_size_radio.isChecked())
            )
        )
        
        self.keep_size_radio.toggled.connect(
            lambda checked: (
                self.days_spinbox.setEnabled(not checked and self.keep_days_radio.isChecked()),
                self.size_spinbox.setEnabled(checked)
            )
        )
        
        retention_group.setLayout(retention_layout)
        layout.addWidget(retention_group)
        
        # 按钮
        button_layout = QHBoxLayout()
        self.ok_button = QPushButton("确定")
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        
        button_layout.addStretch()
        button_layout.addWidget(self.ok_button)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def browse_backup_dir(self):
        """浏览备份目录 - 修复：跳转到对应文件夹"""
        # 获取当前设置的目录
        current_dir = self.backup_dir_edit.text().strip()
        
        # 如果当前目录存在，则直接打开
        if current_dir and os.path.exists(current_dir):
            # 使用QFileDialog打开现有目录
            dir_path = QFileDialog.getExistingDirectory(
                self, "选择备份目录", 
                current_dir,
                QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
            )
        else:
            # 如果目录不存在，从用户主目录开始
            dir_path = QFileDialog.getExistingDirectory(
                self, "选择备份目录",
                str(Path.home()),
                QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
            )
        
        if dir_path:
            self.backup_dir_edit.setText(dir_path)
    
    def manage_backups(self):
        """管理备份"""
        backup_dir = self.backup_dir_edit.text().strip()
        if not backup_dir or not os.path.exists(backup_dir):
            QMessageBox.warning(self, "错误", "备份目录不存在，请先设置有效的备份目录！")
            return
        
        dialog = ManageBackupsDialog(backup_dir, self)
        dialog.exec_()
    
    def get_settings(self):
        """获取设置"""
        # 确定保留策略
        keep_forever = self.keep_forever_radio.isChecked()
        keep_days = self.days_spinbox.value() if self.keep_days_radio.isChecked() else 30
        max_backup_size = self.size_spinbox.value() if self.keep_size_radio.isChecked() else 0
        
        # 获取压缩类型
        compress_type_index = self.compress_type_combo.currentIndex()
        compress_type = 'zip' if compress_type_index == 0 else 'tar.gz'
        
        return {
            'auto_backup': self.auto_backup_checkbox.isChecked(),
            'backup_dir': self.backup_dir_edit.text().strip(),
            'keep_days': keep_days,
            'keep_forever': keep_forever,
            'compress_type': compress_type,
            'compress_level': self.compress_level_slider.value(),
            'include_images': self.include_images_checkbox.isChecked(),
            'max_backup_size': max_backup_size
        }

class ManageBackupsDialog(QDialog):
    """管理备份对话框"""
    
    def __init__(self, backup_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle("备份管理")
        self.setMinimumWidth(600)
        self.setMinimumHeight(400)
        self.backup_dir = backup_dir
        self.system = parent.parent().system if hasattr(parent.parent(), 'system') else None
        self.setup_ui()
        self.load_backups()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # 标题和目录信息
        info_group = QGroupBox("备份目录信息")
        info_layout = QVBoxLayout()
        
        self.dir_label = QLabel(f"备份目录: {self.backup_dir}")
        self.dir_label.setWordWrap(True)
        self.dir_label.setStyleSheet("padding: 5px; background-color: #f0f0f0;")
        
        # 统计信息
        self.stats_label = QLabel("正在加载备份信息...")
        self.stats_label.setStyleSheet("padding: 5px;")
        
        info_layout.addWidget(self.dir_label)
        info_layout.addWidget(self.stats_label)
        info_group.setLayout(info_layout)
        layout.addWidget(info_group)
        
        # 备份列表
        list_group = QGroupBox("备份列表")
        list_layout = QVBoxLayout()
        
        # 备份表格
        self.backup_table = QTableWidget()
        self.backup_table.setColumnCount(4)
        self.backup_table.setHorizontalHeaderLabels(["备份名称", "备份日期", "大小", "操作"])
        self.backup_table.horizontalHeader().setStretchLastSection(True)
        self.backup_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.backup_table.setAlternatingRowColors(True)
        
        list_layout.addWidget(self.backup_table)
        list_group.setLayout(list_layout)
        layout.addWidget(list_group)
        
        # 操作按钮
        button_layout = QHBoxLayout()
        
        self.refresh_btn = QPushButton("🔄 刷新")
        self.refresh_btn.clicked.connect(self.load_backups)
        
        self.delete_selected_btn = QPushButton("🗑️ 删除选中")
        self.delete_selected_btn.clicked.connect(self.delete_selected_backups)
        self.delete_selected_btn.setStyleSheet("background-color: #e74c3c; color: white;")
        
        self.close_btn = QPushButton("关闭")
        self.close_btn.clicked.connect(self.reject)
        
        button_layout.addWidget(self.refresh_btn)
        button_layout.addStretch()
        button_layout.addWidget(self.delete_selected_btn)
        button_layout.addWidget(self.close_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def load_backups(self):
        """加载备份列表"""
        if not self.system:
            QMessageBox.warning(self, "错误", "无法获取系统对象")
            return
        
        backups = self.system.get_backup_list(self.backup_dir)
        
        # 更新统计信息
        total_size = sum(b['size'] for b in backups)
        size_str = self.system._format_size(total_size) if hasattr(self.system, '_format_size') else f"{total_size} 字节"
        self.stats_label.setText(f"备份数量: {len(backups)} | 总大小: {size_str}")
        
        # 设置表格行数
        self.backup_table.setRowCount(len(backups))
        
        # 填充表格
        for row, backup in enumerate(backups):
            # 备份名称
            self.backup_table.setItem(row, 0, QTableWidgetItem(backup['name']))
            
            # 备份日期
            self.backup_table.setItem(row, 1, QTableWidgetItem(backup['date_str']))
            
            # 备份大小
            self.backup_table.setItem(row, 2, QTableWidgetItem(backup['size_str']))
            
            # 操作按钮
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(0, 0, 0, 0)
            
            delete_btn = QPushButton("删除")
            delete_btn.setStyleSheet("padding: 2px 5px; font-size: 12px; background-color: #e74c3c; color: white;")
            delete_btn.clicked.connect(lambda checked, b=backup: self.delete_backup(b))
            
            action_layout.addWidget(delete_btn)
            action_layout.addStretch()
            
            self.backup_table.setCellWidget(row, 3, action_widget)
        
        # 调整列宽
        self.backup_table.resizeColumnsToContents()
    
    def delete_backup(self, backup):
        """删除单个备份"""
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除备份 '{backup['name']}' 吗？\n"
            f"备份日期: {backup['date_str']}\n"
            f"备份大小: {backup['size_str']}\n\n"
            "此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if self.system and self.system.delete_backup(backup['path']):
                QMessageBox.information(self, "成功", "备份已删除！")
                self.load_backups()
            else:
                QMessageBox.warning(self, "错误", "删除备份失败！")
    
    def delete_selected_backups(self):
        """删除选中的备份"""
        selected_rows = set()
        for item in self.backup_table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "提示", "请先选择要删除的备份！")
            return
        
        # 获取选中的备份信息
        selected_backups = []
        for row in sorted(selected_rows):
            backup_name = self.backup_table.item(row, 0).text()
            backup_date = self.backup_table.item(row, 1).text()
            backup_size = self.backup_table.item(row, 2).text()
            
            # 构建备份路径
            backup_path = os.path.join(self.backup_dir, backup_name)
            selected_backups.append({
                'name': backup_name,
                'path': backup_path,
                'date_str': backup_date,
                'size_str': backup_size
            })
        
        # 确认删除
        backup_list = "\n".join([f"- {b['name']} ({b['date_str']}, {b['size_str']})" for b in selected_backups])
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除以下 {len(selected_backups)} 个备份吗？\n\n"
            f"{backup_list}\n\n"
            "此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            deleted_count = 0
            for backup in selected_backups:
                if self.system and self.system.delete_backup(backup['path']):
                    deleted_count += 1
            
            QMessageBox.information(self, "完成", f"已删除 {deleted_count} 个备份！")
            self.load_backups()

class BackupOptionsDialog(QDialog):
    """备份选项对话框"""
    
    def __init__(self, current_settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("备份选项")
        self.setMinimumWidth(400)
        self.current_settings = current_settings
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # 备份信息
        info_group = QGroupBox("备份信息")
        info_layout = QFormLayout()
        
        # 计算数据大小
        data_size = self._calculate_data_size()
        info_layout.addRow("数据大小:", QLabel(self._format_size(data_size)))
        
        # 估计压缩后大小
        estimated_size = data_size * 0.7  # 假设压缩率为70%
        info_layout.addRow("估计压缩后:", QLabel(self._format_size(estimated_size)))
        
        info_group.setLayout(info_layout)
        layout.addWidget(info_group)
        
        # 压缩选项
        compress_group = QGroupBox("压缩选项")
        compress_layout = QVBoxLayout()
        
        # 压缩格式
        format_layout = QHBoxLayout()
        format_layout.addWidget(QLabel("压缩格式:"))
        self.zip_radio = QRadioButton("ZIP (.zip)")
        self.targz_radio = QRadioButton("GZIP (.tar.gz)")
        
        compress_type = self.current_settings.get('compress_type', 'zip')
        if compress_type == 'zip':
            self.zip_radio.setChecked(True)
        else:
            self.targz_radio.setChecked(True)
        
        format_layout.addWidget(self.zip_radio)
        format_layout.addWidget(self.targz_radio)
        format_layout.addStretch()
        compress_layout.addLayout(format_layout)
        
        # 压缩级别
        level_layout = QHBoxLayout()
        level_layout.addWidget(QLabel("压缩级别:"))
        self.level_slider = QSlider(Qt.Horizontal)
        self.level_slider.setRange(1, 9)
        self.level_slider.setValue(self.current_settings.get('compress_level', 6))
        self.level_slider.setTickPosition(QSlider.TicksBelow)
        self.level_slider.setTickInterval(1)
        level_layout.addWidget(self.level_slider)
        
        self.level_label = QLabel(f"级别 {self.level_slider.value()}")
        level_layout.addWidget(self.level_label)
        
        self.level_slider.valueChanged.connect(
            lambda value: self.level_label.setText(f"级别 {value}")
        )
        
        compress_layout.addLayout(level_layout)
        
        # 压缩级别说明
        level_desc = QLabel("(1=最快/压缩率低, 9=最慢/压缩率高)")
        level_desc.setStyleSheet("color: #666; font-size: 11px;")
        compress_layout.addWidget(level_desc)
        
        compress_group.setLayout(compress_layout)
        layout.addWidget(compress_group)
        
        # 按钮
        button_layout = QHBoxLayout()
        self.ok_button = QPushButton("开始备份")
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        
        button_layout.addStretch()
        button_layout.addWidget(self.cancel_button)
        button_layout.addWidget(self.ok_button)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def _calculate_data_size(self):
        """计算数据大小"""
        total_size = 0
        base_path = self.parent().system.base_path if hasattr(self.parent(), 'system') else Path.cwd()
        
        for path, dirs, files in os.walk(base_path):
            for f in files:
                fp = os.path.join(path, f)
                total_size += os.path.getsize(fp)
        
        return total_size
    
    def _format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    
    def get_options(self):
        """获取选项"""
        compress_type = 'zip' if self.zip_radio.isChecked() else 'tar.gz'
        
        return {
            'compress_type': compress_type,
            'compress_level': self.level_slider.value()
        }
    
class BackupManagerDialog(QDialog):
    """备份管理对话框 - 修正版：打开备份目录功能"""
    
    def __init__(self, system, parent=None):
        super().__init__(parent)
        self.system = system
        self.setWindowTitle("备份管理")
        self.setMinimumWidth(800)
        self.setMinimumHeight(500)
        self.setup_ui()
        self.load_backups()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # 标题和说明
        title_label = QLabel("📦 备份文件管理")
        title_label.setStyleSheet("font-size: 18px; font-weight: bold; padding: 10px;")
        layout.addWidget(title_label)
        
        desc_label = QLabel("查看和管理所有备份文件，可删除不再需要的备份以释放空间")
        desc_label.setStyleSheet("color: #666; padding: 5px 10px;")
        layout.addWidget(desc_label)
        
        # 备份目录信息
        backup_settings = self.system.get_backup_settings()
        backup_dir = backup_settings.get('backup_dir', '未设置')
        
        dir_info_group = QGroupBox("备份目录信息")
        dir_layout = QVBoxLayout()
        
        dir_label = QLabel(f"当前备份目录：\n{backup_dir}")
        dir_label.setWordWrap(True)
        dir_label.setStyleSheet("padding: 5px; background-color: #f8f9fa;")
        
        # 计算目录大小（如果存在）
        if os.path.exists(backup_dir):
            dir_size = self._get_folder_size(Path(backup_dir))
            size_label = QLabel(f"目录大小：{self._format_size(dir_size)}")
            size_label.setStyleSheet("color: #666; padding: 2px 5px;")
            dir_layout.addWidget(size_label)
        
        dir_layout.addWidget(dir_label)
        dir_info_group.setLayout(dir_layout)
        layout.addWidget(dir_info_group)
        
        # 备份列表表格
        self.backup_table = QTableWidget()
        self.backup_table.setColumnCount(6)
        self.backup_table.setHorizontalHeaderLabels([
            "备份名称", "创建时间", "备份大小", "备份路径", "状态", "操作"
        ])
        
        # 设置表格属性
        self.backup_table.horizontalHeader().setStretchLastSection(False)
        self.backup_table.setColumnWidth(0, 200)  # 备份名称
        self.backup_table.setColumnWidth(1, 150)  # 创建时间
        self.backup_table.setColumnWidth(2, 100)  # 备份大小
        self.backup_table.setColumnWidth(3, 250)  # 备份路径
        self.backup_table.setColumnWidth(4, 80)   # 状态
        self.backup_table.setColumnWidth(5, 100)  # 操作
        
        self.backup_table.setAlternatingRowColors(True)
        self.backup_table.setSelectionBehavior(QTableWidget.SelectRows)
        
        layout.addWidget(self.backup_table)
        
        # 统计信息
        self.stats_label = QLabel("正在加载...")
        self.stats_label.setStyleSheet("padding: 5px; font-weight: bold;")
        layout.addWidget(self.stats_label)
        
        # 操作按钮
        button_layout = QHBoxLayout()
        
        self.refresh_btn = QPushButton("🔄 刷新列表")
        self.refresh_btn.clicked.connect(self.load_backups)
        
        self.open_backup_dir_btn = QPushButton("📂 打开备份目录")
        self.open_backup_dir_btn.clicked.connect(self.open_backup_directory)
        self.open_backup_dir_btn.setToolTip("直接打开已设置的备份目录")
        
        self.delete_selected_btn = QPushButton("🗑️ 删除选中")
        self.delete_selected_btn.clicked.connect(self.delete_selected_backups)
        self.delete_selected_btn.setStyleSheet("background-color: #e74c3c; color: white;")
        
        button_layout.addWidget(self.refresh_btn)
        button_layout.addWidget(self.open_backup_dir_btn)
        button_layout.addStretch()
        button_layout.addWidget(self.delete_selected_btn)
        
        layout.addLayout(button_layout)
        
        # 关闭按钮
        close_button = QPushButton("关闭")
        close_button.clicked.connect(self.accept)
        layout.addWidget(close_button, alignment=Qt.AlignRight)
        
        self.setLayout(layout)
    
    def load_backups(self):
        """加载备份列表"""
        # 获取备份设置
        backup_settings = self.system.get_backup_settings()
        backup_dir = backup_settings.get('backup_dir', '')
        
        if not backup_dir:
            self.backup_table.setRowCount(0)
            self.stats_label.setText("⚠️ 备份目录未设置，请在备份设置中设置备份目录")
            return
        
        if not os.path.exists(backup_dir):
            self.backup_table.setRowCount(0)
            self.stats_label.setText("⚠️ 备份目录不存在，请检查目录路径或点击'打开备份目录'创建")
            return
        
        # 查找备份文件夹
        backup_path = Path(backup_dir)
        backup_folders = []
        
        try:
            for item in backup_path.iterdir():
                if item.is_dir() and item.name.startswith("shipment_backup_"):
                    try:
                        # 解析备份时间
                        date_str = item.name.replace("shipment_backup_", "")
                        backup_time = datetime.strptime(date_str[:15], "%Y%m%d_%H%M%S")
                        
                        # 计算文件夹大小
                        folder_size = self._get_folder_size(item)
                        
                        backup_folders.append({
                            'name': item.name,
                            'path': str(item),
                            'time': backup_time,
                            'size': folder_size
                        })
                    except:
                        # 如果解析失败，跳过
                        continue
        except FileNotFoundError:
            self.backup_table.setRowCount(0)
            self.stats_label.setText("⚠️ 备份目录不存在，请检查目录路径")
            return
        
        # 按时间排序（最新的在前面）
        backup_folders.sort(key=lambda x: x['time'], reverse=True)
        
        # 更新表格
        self.backup_table.setRowCount(len(backup_folders))
        
        total_size = 0
        for row, backup in enumerate(backup_folders):
            # 备份名称
            name_item = QTableWidgetItem(backup['name'])
            name_item.setData(Qt.UserRole, backup['path'])  # 存储完整路径
            self.backup_table.setItem(row, 0, name_item)
            
            # 创建时间
            time_item = QTableWidgetItem(backup['time'].strftime("%Y-%m-%d %H:%M:%S"))
            self.backup_table.setItem(row, 1, time_item)
            
            # 备份大小
            size_str = self._format_size(backup['size'])
            size_item = QTableWidgetItem(size_str)
            self.backup_table.setItem(row, 2, size_item)
            
            # 备份路径
            path_item = QTableWidgetItem(backup['path'])
            self.backup_table.setItem(row, 3, path_item)
            
            # 状态
            status_item = QTableWidgetItem("✅ 正常")
            status_item.setForeground(QColor("#27ae60"))
            self.backup_table.setItem(row, 4, status_item)
            
            # 操作按钮
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(0, 0, 0, 0)
            
            view_btn = QPushButton("查看")
            view_btn.setStyleSheet("padding: 2px 5px; font-size: 12px;")
            view_btn.clicked.connect(lambda checked, path=backup['path']: self.view_backup(path))
            
            delete_btn = QPushButton("删除")
            delete_btn.setStyleSheet("padding: 2px 5px; font-size: 12px; background-color: #e74c3c; color: white;")
            delete_btn.clicked.connect(lambda checked, path=backup['path']: self.delete_backup(path))
            
            action_layout.addWidget(view_btn)
            action_layout.addWidget(delete_btn)
            action_layout.addStretch()
            
            self.backup_table.setCellWidget(row, 5, action_widget)
            
            total_size += backup['size']
        
        # 更新统计信息
        count = len(backup_folders)
        self.stats_label.setText(f"📊 共找到 {count} 个备份，总大小: {self._format_size(total_size)}")
    
    def _get_folder_size(self, folder_path):
        """计算文件夹大小"""
        total_size = 0
        for path, dirs, files in os.walk(folder_path):
            for f in files:
                fp = os.path.join(path, f)
                total_size += os.path.getsize(fp)
        return total_size
    
    def _format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    
    def open_backup_directory(self):
        """打开备份目录 - 修复：直接打开已设置的备份目录"""
        backup_settings = self.system.get_backup_settings()
        backup_dir = backup_settings.get('backup_dir', '')
        
        if not backup_dir:
            QMessageBox.warning(self, "错误", "备份目录未设置！")
            return
        
        # 检查目录是否存在
        if not os.path.exists(backup_dir):
            # 尝试创建目录
            try:
                os.makedirs(backup_dir, exist_ok=True)
                QMessageBox.information(self, "成功", f"已创建备份目录：\n{backup_dir}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"无法创建备份目录：\n{str(e)}")
                return
        
        # 直接打开目录
        try:
            if sys.platform == "win32":
                os.startfile(backup_dir)
            elif sys.platform == "darwin":
                subprocess.Popen(['open', backup_dir])
            else:
                subprocess.Popen(['xdg-open', backup_dir])
        except Exception as e:
            QMessageBox.critical(self, "错误", f"无法打开备份目录：\n{str(e)}")
    
    def view_backup(self, backup_path):
        """查看备份内容"""
        if not os.path.exists(backup_path):
            QMessageBox.warning(self, "错误", "备份文件夹不存在！")
            return
        
        # 直接打开文件夹
        try:
            if sys.platform == "win32":
                os.startfile(backup_path)
            elif sys.platform == "darwin":
                subprocess.Popen(['open', backup_path])
            else:
                subprocess.Popen(['xdg-open', backup_path])
        except Exception as e:
            QMessageBox.critical(self, "错误", f"无法打开文件夹：\n{str(e)}")
    
    def delete_backup(self, backup_path):
        """删除单个备份"""
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除备份吗？\n\n"
            f"备份路径：{backup_path}\n\n"
            "此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            try:
                shutil.rmtree(backup_path)
                QMessageBox.information(self, "成功", "备份已删除！")
                self.load_backups()  # 刷新列表
            except Exception as e:
                QMessageBox.critical(self, "错误", f"删除失败：\n{str(e)}")
    
    def delete_selected_backups(self):
        """删除选中的备份"""
        selected_rows = set()
        for item in self.backup_table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "提示", "请先选择要删除的备份！")
            return
        
        # 获取选中的备份路径
        backup_paths = []
        for row in selected_rows:
            item = self.backup_table.item(row, 0)
            if item:
                path = item.data(Qt.UserRole)
                if path and os.path.exists(path):
                    backup_paths.append(path)
        
        if not backup_paths:
            QMessageBox.warning(self, "错误", "选中的备份不存在！")
            return
        
        # 确认删除
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除选中的 {len(backup_paths)} 个备份吗？\n\n"
            "此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            deleted_count = 0
            failed_count = 0
            
            for path in backup_paths:
                try:
                    shutil.rmtree(path)
                    deleted_count += 1
                except Exception as e:
                    failed_count += 1
                    print(f"删除备份失败 {path}: {e}")
            
            if failed_count == 0:
                QMessageBox.information(self, "成功", f"已成功删除 {deleted_count} 个备份！")
            else:
                QMessageBox.warning(self, "部分成功", f"成功删除 {deleted_count} 个备份，失败 {failed_count} 个")
            
            self.load_backups()  # 刷新列表

class MainWindow(QMainWindow):
    """主窗口"""
    
    def __init__(self):
        super().__init__()
        
        # 初始化系统
        self.system = ShipmentRecordSystem()
        
        # 存储图片路径的字典，键为图片显示名，值为实际路径
        self.image_paths_dict = {}
        
        # 设置窗口属性
        self.setWindowTitle("CoCo制作的 出货记录管理系统 - 测试中")
        self.setGeometry(100, 100, 1200, 700)
        
        # 设置应用图标
        self.setWindowIcon(self.create_icon())
        
        # 初始化UI
        self.setup_ui()
        
        # 加载数据
        self.load_data()

    def create_icon(self):
        """创建或加载图标"""
        icon_dir = Path.home() / ".shipment_manager" / "icons"
        icon_dir.mkdir(parents=True, exist_ok=True)
        icon_path = icon_dir / "app_icon.png"
        
        # 如果图标文件不存在，创建一个简单的图标
        if not icon_path.exists():
            try:
                from PIL import Image, ImageDraw, ImageFont
                img = Image.new('RGB', (64, 64), color=(74, 144, 226))
                draw = ImageDraw.Draw(img)
                draw.rectangle([10, 10, 54, 54], fill=(255, 255, 255))
                draw.text((20, 20), "SM", fill=(74, 144, 226))
                img.save(icon_path)
            except:
                # 如果PIL不可用，创建一个空图标
                pass
        
        if icon_path.exists():
            return QIcon(str(icon_path))
        return QIcon()
    
    def setup_ui(self):
        """设置用户界面"""
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        
        # 创建选项卡
        self.tab_widget = QTabWidget()
        
        # 添加各选项卡
        self.setup_dashboard_tab()
        self.setup_records_tab()
        self.setup_add_tab()
        self.setup_statistics_tab()
        self.setup_settings_tab()
        
        main_layout.addWidget(self.tab_widget)
        
        # 创建状态栏
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("就绪")
        
        # 创建菜单栏
        self.setup_menu_bar()
    
    def setup_menu_bar(self):
        """设置菜单栏"""
        menubar = self.menuBar()
        
        # 文件菜单
        file_menu = menubar.addMenu("文件")
        
        new_action = QAction("新建记录", self)
        new_action.triggered.connect(lambda: self.tab_widget.setCurrentIndex(2))
        file_menu.addAction(new_action)
        
        file_menu.addSeparator()
        
        export_action = QAction("导出数据", self)
        export_action.triggered.connect(self.export_data)
        file_menu.addAction(export_action)
        
        backup_action = QAction("备份数据", self)
        backup_action.triggered.connect(self.backup_data)
        file_menu.addAction(backup_action)
        
        # 新增：备份管理菜单项
        backup_manager_action = QAction("备份管理", self)
        backup_manager_action.triggered.connect(self.show_backup_manager)
        file_menu.addAction(backup_manager_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction("退出", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # 工具菜单
        tools_menu = menubar.addMenu("工具")
        
        change_data_dir_action = QAction("修改数据目录", self)
        change_data_dir_action.triggered.connect(self.change_data_dir)
        tools_menu.addAction(change_data_dir_action)
        
        backup_settings_action = QAction("备份设置", self)
        backup_settings_action.triggered.connect(self.show_backup_settings)
        tools_menu.addAction(backup_settings_action)
        
        tools_menu.addSeparator()
        
        refresh_action = QAction("刷新数据", self)
        refresh_action.triggered.connect(self.refresh_data)
        tools_menu.addAction(refresh_action)
        
        # 帮助菜单
        help_menu = menubar.addMenu("帮助")
        
        about_action = QAction("关于", self)
        about_action.triggered.connect(self.show_about_dialog)
        help_menu.addAction(about_action)

    def show_backup_manager(self):
        """显示备份管理对话框"""
        dialog = BackupManagerDialog(self.system, self)
        dialog.exec_()

    def show_about_dialog(self):
        """显示关于对话框"""
        about_text = """
        <h3>出货记录管理系统</h3>
        <p><b>版本：</b>2.0.0</p>
        <p><b>制作者：</b>CoCo</p>
        <p><b>功能特性：</b></p>
        <ul>
            <li>出货记录管理</li>
            <li>源代码文件存储</li>
            <li>图片附件支持</li>
            <li>数据备份功能</li>
            <li>统计分析报表</li>
            <li>备份管理功能</li>
        </ul>
        <p><b>技术支持：</b></p>
        <p>如有问题或建议，请联系开发者。</p>
        <p><b>版权信息：</b></p>
        <p>© CoCo 版权所有</p>
        """
        
        QMessageBox.about(self, "关于", about_text)
    
    def setup_dashboard_tab(self):
        """设置仪表板选项卡"""
        dashboard_tab = QWidget()
        layout = QVBoxLayout(dashboard_tab)
        
        # 欢迎标题
        title_label = QLabel("出货记录管理系统")
        title_label.setStyleSheet("""
            font-size: 24px;
            font-weight: bold;
            color: #2c3e50;
            padding: 10px;
        """)
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)
        
        # 分隔线
        line = QLabel()
        line.setFrameShape(QLabel.HLine)
        line.setStyleSheet("background-color: #bdc3c7;")
        layout.addWidget(line)
        
        # 统计卡片区域
        stats_widget = self.create_stats_cards()
        layout.addWidget(stats_widget)
        
        # 最近活动
        recent_group = QGroupBox("最近活动")
        recent_layout = QVBoxLayout()
        
        self.recent_list = QListWidget()
        self.recent_list.itemDoubleClicked.connect(self.on_recent_item_double_clicked)
        recent_layout.addWidget(self.recent_list)
        
        recent_group.setLayout(recent_layout)
        layout.addWidget(recent_group)
        
        # 快捷操作按钮
        quick_actions = QWidget()
        quick_layout = QHBoxLayout(quick_actions)
        
        add_btn = QPushButton("📝 添加新记录")
        add_btn.clicked.connect(lambda: self.tab_widget.setCurrentIndex(2))
        add_btn.setStyleSheet("font-size: 14px; padding: 10px;")
        
        view_btn = QPushButton("📋 查看所有记录")
        view_btn.clicked.connect(lambda: self.tab_widget.setCurrentIndex(1))
        view_btn.setStyleSheet("font-size: 14px; padding: 10px;")
        
        backup_btn = QPushButton("💾 立即备份")
        backup_btn.clicked.connect(self.backup_data)
        backup_btn.setStyleSheet("font-size: 14px; padding: 10px; background-color: #3498db; color: white;")
        
        quick_layout.addWidget(add_btn)
        quick_layout.addWidget(view_btn)
        quick_layout.addWidget(backup_btn)
        quick_layout.addStretch()
        
        layout.addWidget(quick_actions)
        
        layout.addStretch()
        
        self.tab_widget.addTab(dashboard_tab, "🏠 仪表板")
    
    def create_stats_cards(self):
        """创建统计卡片"""
        container = QWidget()
        layout = QHBoxLayout(container)
        
        # 卡片样式
        card_style = """
            QLabel {
                font-size: 14px;
                color: #7f8c8d;
                padding: 5px;
            }
            QLabel#value {
                font-size: 28px;
                font-weight: bold;
                color: #2c3e50;
            }
        """
        
        # 总记录数卡片
        total_card = self.create_card("总记录数", "0", "#3498db")
        layout.addWidget(total_card)
        
        # 公司数卡片
        company_card = self.create_card("合作公司", "0", "#2ecc71")
        layout.addWidget(company_card)
        
        # 产品数卡片
        product_card = self.create_card("产品数量", "0", "#e74c3c")
        layout.addWidget(product_card)
        
        # 总大小卡片
        size_card = self.create_card("总数据量", "0 MB", "#f39c12")
        layout.addWidget(size_card)
        
        # 数据目录卡片
        dir_card = self.create_card("数据目录", "查看", "#9b59b6")
        layout.addWidget(dir_card)
        
        layout.addStretch()
        
        return container
    
    def create_card(self, title, value, color):
        """创建单个统计卡片"""
        card = QWidget()
        card.setStyleSheet(f"""
            QWidget {{
                background-color: white;
                border-radius: 8px;
                border-left: 5px solid {color};
                padding: 15px;
                margin: 5px;
            }}
        """)
        card.setMinimumWidth(120)
        
        layout = QVBoxLayout(card)
        
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 14px; color: #7f8c8d;")
        
        value_label = QLabel(value)
        value_label.setObjectName("value")
        
        # 如果是数据目录卡片，添加点击事件
        if title == "数据目录":
            value_label.setStyleSheet("""
                font-size: 12px;
                color: #9b59b6;
                text-decoration: underline;
                cursor: pointer;
            """)
            value_label.mousePressEvent = lambda e: self.show_data_dir_info()
        
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addStretch()
        
        # 保存引用以便更新
        if title == "总记录数":
            self.total_count_label = value_label
        elif title == "合作公司":
            self.company_count_label = value_label
        elif title == "产品数量":
            self.product_count_label = value_label
        elif title == "总数据量":
            self.total_size_label = value_label
        elif title == "数据目录":
            self.data_dir_label = value_label
        
        return card
    
    def show_data_dir_info(self):
        """显示数据目录信息"""
        data_dir = self.system.base_path
        size = self._get_directory_size(data_dir)
        size_str = self._format_size(size)
        
        info = f"""
        <h3>数据目录信息</h3>
        <p><b>目录路径:</b><br>{data_dir}</p>
        <p><b>目录大小:</b> {size_str}</p>
        <p><b>记录文件:</b> {data_dir / 'shipment_data.json'}</p>
        <p><b>备份目录:</b> {data_dir / 'backups' if (data_dir / 'backups').exists() else '未设置'}</p>
        """
        
        QMessageBox.information(self, "数据目录信息", info)
    
    def _get_directory_size(self, directory):
        """获取目录大小"""
        total_size = 0
        for path, dirs, files in os.walk(directory):
            for f in files:
                fp = os.path.join(path, f)
                total_size += os.path.getsize(fp)
        return total_size
    
    def _format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    
    def on_recent_item_double_clicked(self, item):
        """最近活动项双击事件"""
        # 这里可以添加查看记录详情的功能
        pass
    
    def setup_records_tab(self):
        """设置记录管理选项卡"""
        records_tab = QWidget()
        layout = QVBoxLayout(records_tab)
        
        # 搜索和过滤区域
        filter_group = QGroupBox("搜索和过滤")
        filter_layout = QGridLayout()
        
        # 公司名称
        filter_layout.addWidget(QLabel("公司:"), 0, 0)
        self.company_filter = QLineEdit()
        self.company_filter.setPlaceholderText("输入公司名称...")
        filter_layout.addWidget(self.company_filter, 0, 1)
        
        # 产品名称
        filter_layout.addWidget(QLabel("产品:"), 0, 2)
        self.product_filter = QLineEdit()
        self.product_filter.setPlaceholderText("输入产品名称...")
        filter_layout.addWidget(self.product_filter, 0, 3)
        
        # 日期范围
        filter_layout.addWidget(QLabel("开始日期:"), 1, 0)
        self.start_date_filter = QDateEdit()
        self.start_date_filter.setDate(QDate.currentDate().addMonths(-1))
        self.start_date_filter.setCalendarPopup(True)
        self.start_date_filter.setDisplayFormat("yyyy-MM-dd")
        filter_layout.addWidget(self.start_date_filter, 1, 1)
        
        filter_layout.addWidget(QLabel("结束日期:"), 1, 2)
        self.end_date_filter = QDateEdit()
        self.end_date_filter.setDate(QDate.currentDate())
        self.end_date_filter.setCalendarPopup(True)
        self.end_date_filter.setDisplayFormat("yyyy-MM-dd")
        filter_layout.addWidget(self.end_date_filter, 1, 3)
        
        # 排序方式
        filter_layout.addWidget(QLabel("排序:"), 2, 0)
        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["出货日期", "公司名称", "产品名称", "创建时间"])
        filter_layout.addWidget(self.sort_combo, 2, 1)
        
        # 排序顺序
        self.sort_order_combo = QComboBox()
        self.sort_order_combo.addItems(["升序", "降序"])
        filter_layout.addWidget(self.sort_order_combo, 2, 3)
        
        # 按钮
        self.search_btn = QPushButton("🔍 搜索")
        self.search_btn.clicked.connect(self.search_records)
        self.search_btn.setStyleSheet("padding: 5px 15px;")
        
        self.reset_btn = QPushButton("🔄 重置")
        self.reset_btn.clicked.connect(self.reset_filters)
        self.reset_btn.setStyleSheet("padding: 5px 15px;")
        
        filter_layout.addWidget(self.search_btn, 2, 4)
        filter_layout.addWidget(self.reset_btn, 2, 5)
        
        filter_group.setLayout(filter_layout)
        layout.addWidget(filter_group)
        
        # 记录表格
        self.records_table = QTableWidget()
        self.records_table.setColumnCount(8)  # 将编辑按钮合并到操作栏，减少一列
        self.records_table.setHorizontalHeaderLabels([
            "ID", "出货日期", "公司名称", "产品名称", 
            "版本", "创建时间", "图片", "操作"
        ])
        
        # 设置表格属性
        self.records_table.horizontalHeader().setStretchLastSection(True)
        self.records_table.setColumnWidth(6, 80)  # 图片列宽度
        self.records_table.setAlternatingRowColors(True)
        self.records_table.setSelectionBehavior(QTableWidget.SelectRows)
        
        layout.addWidget(self.records_table)
        
        # 操作按钮区域
        button_layout = QHBoxLayout()
        
        self.refresh_btn = QPushButton("🔄 刷新")
        self.refresh_btn.clicked.connect(self.refresh_records_table)
        
        self.export_btn = QPushButton("📤 导出选中")
        self.export_btn.clicked.connect(self.export_selected)
        
        self.delete_btn = QPushButton("🗑️ 删除选中")
        self.delete_btn.clicked.connect(self.delete_selected)
        self.delete_btn.setStyleSheet("background-color: #e74c3c; color: white;")
        
        button_layout.addWidget(self.refresh_btn)
        button_layout.addStretch()
        button_layout.addWidget(self.export_btn)
        button_layout.addWidget(self.delete_btn)
        
        layout.addLayout(button_layout)
        
        self.tab_widget.addTab(records_tab, "📋 记录管理")
    
    def setup_add_tab(self):
        """设置添加记录选项卡"""
        add_tab = QWidget()
        layout = QVBoxLayout(add_tab)
        
        # 使用对话框式的添加界面
        self.add_record_widget = QWidget()
        add_layout = QVBoxLayout(self.add_record_widget)
        
        # 标题
        title_label = QLabel("添加出货记录")
        title_label.setStyleSheet("""
            font-size: 20px;
            font-weight: bold;
            color: #2c3e50;
            padding: 10px;
            border-bottom: 2px solid #3498db;
        """)
        title_label.setAlignment(Qt.AlignCenter)
        add_layout.addWidget(title_label)
        
        # 表单区域
        form_scroll = QScrollArea()
        form_widget = QWidget()
        form_widget_layout = QVBoxLayout(form_widget)
        
        # 基本信息组
        basic_group = QGroupBox("基本信息（*为必填项）")
        basic_layout = QFormLayout()
        
        self.add_company = QLineEdit()
        self.add_company.setPlaceholderText("请输入公司名称")
        basic_layout.addRow("公司名称*:", self.add_company)
        
        self.add_product = QLineEdit()
        self.add_product.setPlaceholderText("请输入产品名称")
        basic_layout.addRow("产品名称*:", self.add_product)
        
        self.add_version = QLineEdit()
        self.add_version.setPlaceholderText("例如: 1.0.0")
        basic_layout.addRow("产品版本*:", self.add_version)
        
        self.add_date = QDateEdit()
        self.add_date.setDate(QDate.currentDate())
        self.add_date.setCalendarPopup(True)
        self.add_date.setDisplayFormat("yyyy-MM-dd")
        basic_layout.addRow("出货日期*:", self.add_date)
        
        # 主板源代码路径（必填）
        mainboard_layout = QHBoxLayout()
        self.add_mainboard = QLineEdit()
        self.add_mainboard.setPlaceholderText("选择主板源代码文件或文件夹")
        self.browse_mainboard_btn = QPushButton("浏览...")
        self.browse_mainboard_btn.clicked.connect(lambda: self.browse_for_source(self.add_mainboard))
        mainboard_layout.addWidget(self.add_mainboard)
        mainboard_layout.addWidget(self.browse_mainboard_btn)
        basic_layout.addRow("主板源代码*:", mainboard_layout)
        
        # 面板源代码路径（可选）
        panel_layout = QHBoxLayout()
        self.add_panel = QLineEdit()
        self.add_panel.setPlaceholderText("选择面板源代码文件或文件夹（可选）")
        self.browse_panel_btn = QPushButton("浏览...")
        self.browse_panel_btn.clicked.connect(lambda: self.browse_for_source(self.add_panel))
        panel_layout.addWidget(self.add_panel)
        panel_layout.addWidget(self.browse_panel_btn)
        basic_layout.addRow("面板源代码:", panel_layout)
        
        basic_group.setLayout(basic_layout)
        form_widget_layout.addWidget(basic_group)
        
        # 备注和图片组
        notes_group = QGroupBox("备注和图片附件")
        notes_layout = QVBoxLayout()
        
        self.add_notes = QTextEdit()
        self.add_notes.setMaximumHeight(150)
        self.add_notes.setPlaceholderText("可选的备注信息...")
        notes_layout.addWidget(QLabel("备注:"))
        notes_layout.addWidget(self.add_notes)
        
        # 图片附件
        images_group = QGroupBox("图片附件（可选）")
        images_layout = QVBoxLayout()
        
        # 图片列表
        self.add_images_list = QListWidget()
        self.add_images_list.setMaximumHeight(100)
        images_layout.addWidget(self.add_images_list)
        
        # 图片按钮
        image_buttons_layout = QHBoxLayout()
        self.add_image_btn = QPushButton("添加图片")
        self.add_image_btn.clicked.connect(self.add_image_to_record)
        self.remove_image_btn = QPushButton("移除选中")
        self.remove_image_btn.clicked.connect(self.remove_selected_image_from_record)
        self.clear_images_btn = QPushButton("清空所有")
        self.clear_images_btn.clicked.connect(self.clear_all_images_from_record)
        
        image_buttons_layout.addWidget(self.add_image_btn)
        image_buttons_layout.addWidget(self.remove_image_btn)
        image_buttons_layout.addWidget(self.clear_images_btn)
        image_buttons_layout.addStretch()
        
        images_layout.addLayout(image_buttons_layout)
        images_group.setLayout(images_layout)
        notes_layout.addWidget(images_group)
        
        notes_group.setLayout(notes_layout)
        form_widget_layout.addWidget(notes_group)
        
        # 验证状态
        self.validation_status = QLabel()
        self.validation_status.setStyleSheet("color: red; padding: 10px;")
        form_widget_layout.addWidget(self.validation_status)
        
        form_widget_layout.addStretch()
        
        # 设置滚动区域
        form_widget.setLayout(form_widget_layout)
        form_scroll.setWidget(form_widget)
        form_scroll.setWidgetResizable(True)
        add_layout.addWidget(form_scroll)
        
        # 添加按钮
        add_buttons_layout = QHBoxLayout()
        
        self.add_record_btn = QPushButton("✅ 添加记录")
        self.add_record_btn.clicked.connect(self.add_new_record)
        self.add_record_btn.setStyleSheet("""
            background-color: #2ecc71;
            color: white;
            font-size: 16px;
            padding: 15px;
            border-radius: 8px;
        """)
        
        self.clear_form_btn = QPushButton("清除表单")
        self.clear_form_btn.clicked.connect(self.clear_add_form)
        
        add_buttons_layout.addStretch()
        add_buttons_layout.addWidget(self.clear_form_btn)
        add_buttons_layout.addWidget(self.add_record_btn)
        
        add_layout.addLayout(add_buttons_layout)
        
        # 将添加记录小部件添加到主布局
        layout.addWidget(self.add_record_widget)
        
        self.tab_widget.addTab(add_tab, "➕ 添加记录")
    
    def browse_for_source(self, target_lineedit):
        """浏览源代码路径 - 修复Bug：避免重复弹出窗口"""
        # 创建自定义对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("选择源代码")
        dialog.setModal(True)
        dialog.setMinimumWidth(400)
        
        layout = QVBoxLayout(dialog)
        
        # 选项按钮
        button_layout = QHBoxLayout()
        
        file_button = QPushButton("选择文件")
        folder_button = QPushButton("选择文件夹")
        cancel_button = QPushButton("取消")
        
        button_layout.addWidget(file_button)
        button_layout.addWidget(folder_button)
        button_layout.addWidget(cancel_button)
        
        layout.addLayout(button_layout)
        
        # 连接信号
        def select_file():
            # 设置初始目录为用户上次访问的目录
            current_path = target_lineedit.text()
            if current_path and os.path.exists(current_path):
                if os.path.isfile(current_path):
                    initial_dir = os.path.dirname(current_path)
                else:
                    initial_dir = current_path
            else:
                initial_dir = ""
            
            file_path, _ = QFileDialog.getOpenFileName(
                dialog, "选择源代码文件", 
                initial_dir, 
                "所有文件 (*.*)"
            )
            if file_path:
                target_lineedit.setText(file_path)
                dialog.accept()
        
        def select_folder():
            # 设置初始目录为用户上次访问的目录
            current_path = target_lineedit.text()
            if current_path and os.path.exists(current_path):
                if os.path.isfile(current_path):
                    initial_dir = os.path.dirname(current_path)
                else:
                    initial_dir = current_path
            else:
                initial_dir = ""
            
            folder_path = QFileDialog.getExistingDirectory(
                dialog, "选择源代码文件夹", initial_dir
            )
            if folder_path:
                target_lineedit.setText(folder_path)
                dialog.accept()
        
        file_button.clicked.connect(select_file)
        folder_button.clicked.connect(select_folder)
        cancel_button.clicked.connect(dialog.reject)
        
        dialog.exec_()
        
    def add_image_to_record(self):
        """添加图片到记录"""
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "选择图片文件", 
            "", 
            "图片文件 (*.png *.jpg *.jpeg *.bmp *.gif);;所有文件 (*.*)"
        )
        
        added_count = 0
        for file_path in file_paths:
            if file_path and os.path.exists(file_path):
                # 检查文件大小（限制过大文件）
                file_size = os.path.getsize(file_path)
                max_size = 10 * 1024 * 1024  # 10MB
                
                if file_size > max_size:
                    reply = QMessageBox.question(
                        self, "文件过大",
                        f"文件 '{os.path.basename(file_path)}' 大小 {self._format_size(file_size)}，超过10MB，是否继续添加？",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No
                    )
                    if reply != QMessageBox.Yes:
                        continue
                
                file_name = os.path.basename(file_path)
                
                # 检查是否已添加同名文件
                if file_name in self.image_paths_dict:
                    # 如果已存在，询问是否替换
                    reply = QMessageBox.question(
                        self, "文件已存在",
                        f"文件 '{file_name}' 已存在，是否替换？",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No
                    )
                    if reply == QMessageBox.Yes:
                        # 从列表中移除旧项
                        for i in range(self.add_images_list.count()):
                            item = self.add_images_list.item(i)
                            if item.text() == file_name:
                                self.add_images_list.takeItem(i)
                                break
                    else:
                        continue
                
                # 添加到列表
                item = QListWidgetItem(file_name)
                item.setToolTip(f"路径: {file_path}\n大小: {self._format_size(file_size)}")
                self.add_images_list.addItem(item)
                
                # 存储实际路径
                self.image_paths_dict[file_name] = file_path
                added_count += 1
        
        if added_count > 0:
            self.status_bar.showMessage(f"已添加 {added_count} 张图片")
    
    def validate_add_form(self):
        """验证添加表单"""
        errors = []
        
        # 检查必填项
        if not self.add_company.text().strip():
            errors.append("公司名称")
        
        if not self.add_product.text().strip():
            errors.append("产品名称")
        
        if not self.add_version.text().strip():
            errors.append("产品版本")
        
        if not self.add_mainboard.text().strip():
            errors.append("主板源代码路径")
        else:
            # 检查主板源代码路径是否存在
            mainboard_path = self.add_mainboard.text().strip()
            if not os.path.exists(mainboard_path):
                errors.append("主板源代码路径不存在")
        
        # 检查面板源代码路径（如果填写了）
        panel_path = self.add_panel.text().strip()
        if panel_path and not os.path.exists(panel_path):
            errors.append("面板源代码路径不存在")
        
        if errors:
            error_text = "请检查以下项目: " + ", ".join(errors)
            self.validation_status.setText(error_text)
            return False
        else:
            self.validation_status.setText("")
            return True
    
    def remove_selected_image_from_record(self):
        """从记录中移除选中的图片"""
        selected_items = self.add_images_list.selectedItems()
        if not selected_items:
            return
        
        for item in selected_items:
            file_name = item.text()
            # 从列表中移除
            row = self.add_images_list.row(item)
            self.add_images_list.takeItem(row)
            # 从字典中移除
            if file_name in self.image_paths_dict:
                del self.image_paths_dict[file_name]
    
    def clear_all_images_from_record(self):
        """清空记录中的所有图片"""
        reply = QMessageBox.question(
            self, "确认清空",
            "确定要清空所有图片吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.add_images_list.clear()
            self.image_paths_dict.clear()
    
    def add_new_record(self):
        """添加新记录"""
        # 验证表单
        if not self.validate_add_form():
            QMessageBox.warning(self, "信息不完整", "信息记录不完整，不可进行添加！")
            return
        
        # 收集图片路径 - 从字典中获取实际路径
        image_paths = list(self.image_paths_dict.values())
        
        try:
            # 添加记录
            record = self.system.add_record(
                company=self.add_company.text().strip(),
                product=self.add_product.text().strip(),
                version=self.add_version.text().strip(),
                mainboard_path=self.add_mainboard.text().strip(),
                panel_path=self.add_panel.text().strip() if self.add_panel.text().strip() else None,
                date=self.add_date.date().toString("yyyy-MM-dd"),
                notes=self.add_notes.toPlainText().strip(),
                images=image_paths
            )
            
            # 显示成功消息
            QMessageBox.information(self, "成功", f"记录添加成功！\n记录ID: {record['id']}")
            
            # 清空表单
            self.clear_add_form()
            
            # 刷新数据
            self.load_data()
            
            # 切换到记录管理选项卡
            self.tab_widget.setCurrentIndex(1)
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"添加记录失败：\n{str(e)}")
            import traceback
            traceback.print_exc()  # 打印详细错误信息
    def clear_add_form(self):
        """清空添加表单"""
        self.add_company.clear()
        self.add_product.clear()
        self.add_version.clear()
        self.add_mainboard.clear()
        self.add_panel.clear()
        self.add_notes.clear()
        self.add_images_list.clear()
        self.add_date.setDate(QDate.currentDate())
        self.validation_status.setText("")
        # 清空图片路径字典
        self.image_paths_dict.clear()
    
    def setup_statistics_tab(self):
        """设置统计信息选项卡"""
        stats_tab = QWidget()
        layout = QVBoxLayout(stats_tab)
        
        # 统计概览
        overview_group = QGroupBox("统计概览")
        overview_layout = QGridLayout()
        
        # 创建统计项
        stats_labels = [
            ("总记录数:", "total_stats"),
            ("合作公司数:", "companies_stats"),
            ("产品种类:", "products_stats"),
            ("总数据量:", "size_stats"),
            ("最早记录:", "earliest_stats"),
            ("最新记录:", "latest_stats")
        ]
        
        row, col = 0, 0
        for label_text, attr_name in stats_labels:
            overview_layout.addWidget(QLabel(label_text), row, col * 2)
            label = QLabel("--")
            label.setStyleSheet("font-weight: bold; color: #2c3e50;")
            setattr(self, attr_name, label)
            overview_layout.addWidget(label, row, col * 2 + 1)
            
            col += 1
            if col > 1:
                col = 0
                row += 1
        
        overview_group.setLayout(overview_layout)
        layout.addWidget(overview_group)
        
        # 分布统计
        self.setup_charts_section(layout)
        
        self.tab_widget.addTab(stats_tab, "📊 统计分析")
    
    def setup_charts_section(self, parent_layout):
        """设置图表区域"""
        # 使用表格模拟图表
        charts_group = QGroupBox("分布统计")
        charts_layout = QVBoxLayout()
        
        # 按公司分布
        company_group = QGroupBox("按公司分布")
        company_layout = QVBoxLayout()
        self.company_distribution = QTextEdit()
        self.company_distribution.setReadOnly(True)
        self.company_distribution.setMaximumHeight(150)
        company_layout.addWidget(self.company_distribution)
        company_group.setLayout(company_layout)
        
        # 按产品分布
        product_group = QGroupBox("按产品分布")
        product_layout = QVBoxLayout()
        self.product_distribution = QTextEdit()
        self.product_distribution.setReadOnly(True)
        self.product_distribution.setMaximumHeight(150)
        product_layout.addWidget(self.product_distribution)
        product_group.setLayout(product_layout)
        
        # 按月分布
        month_group = QGroupBox("按月分布")
        month_layout = QVBoxLayout()
        self.month_distribution = QTextEdit()
        self.month_distribution.setReadOnly(True)
        self.month_distribution.setMaximumHeight(150)
        month_layout.addWidget(self.month_distribution)
        month_group.setLayout(month_layout)
        
        charts_layout.addWidget(company_group)
        charts_layout.addWidget(product_group)
        charts_layout.addWidget(month_group)
        
        charts_group.setLayout(charts_layout)
        parent_layout.addWidget(charts_group)
    
    def setup_settings_tab(self):
        """设置系统设置选项卡"""
        settings_tab = QWidget()
        layout = QVBoxLayout(settings_tab)
        
        # 数据设置
        data_group = QGroupBox("数据设置")
        data_layout = QFormLayout()
        
        # 数据目录
        data_layout.addRow(QLabel("数据目录:"))
        dir_layout = QHBoxLayout()
        self.data_dir_label = QLabel(str(self.system.base_path))
        self.data_dir_label.setStyleSheet("padding: 5px; border: 1px solid #ccc;")
        self.data_dir_label.setWordWrap(True)
        self.change_data_dir_btn = QPushButton("修改...")
        self.change_data_dir_btn.clicked.connect(self.change_data_dir)
        dir_layout.addWidget(self.data_dir_label)
        dir_layout.addWidget(self.change_data_dir_btn)
        data_layout.addRow(dir_layout)
        
        data_group.setLayout(data_layout)
        layout.addWidget(data_group)
        
        # 备份设置组
        backup_group = QGroupBox("备份设置")
        backup_layout = QVBoxLayout()
        
        # 备份设置按钮
        backup_settings_layout = QHBoxLayout()
        self.backup_settings_btn = QPushButton("⚙️ 备份设置...")
        self.backup_settings_btn.clicked.connect(self.show_backup_settings)
        backup_settings_layout.addWidget(self.backup_settings_btn)
        
        # 新增：备份管理按钮
        self.backup_manager_btn = QPushButton("📦 备份管理...")
        self.backup_manager_btn.clicked.connect(self.show_backup_manager)
        backup_settings_layout.addWidget(self.backup_manager_btn)
        
        backup_settings_layout.addStretch()
        backup_layout.addLayout(backup_settings_layout)
        
        # 立即备份按钮
        self.backup_btn = QPushButton("💾 立即备份数据")
        self.backup_btn.clicked.connect(self.backup_data)
        self.backup_btn.setStyleSheet("background-color: #3498db; color: white;")
        backup_layout.addWidget(self.backup_btn)
        
        backup_group.setLayout(backup_layout)
        layout.addWidget(backup_group)
        
        # 导出设置
        export_group = QGroupBox("导出设置")
        export_layout = QVBoxLayout()
        
        self.export_csv_btn = QPushButton("📤 导出为CSV")
        self.export_csv_btn.clicked.connect(self.export_data)
        
        export_layout.addWidget(self.export_csv_btn)
        export_group.setLayout(export_layout)
        layout.addWidget(export_group)
        
        layout.addStretch()
        
        self.tab_widget.addTab(settings_tab, "⚙️ 系统设置")

    def load_data(self):
        """加载数据并更新UI"""
        # 更新统计数据
        stats = self.system.get_statistics()
        
        # 更新仪表板
        self.total_count_label.setText(str(stats['total_records']))
        self.company_count_label.setText(str(stats['total_companies']))
        self.product_count_label.setText(str(stats['total_products']))
        self.total_size_label.setText(self.system._format_size(stats['total_size']))
        
        # 更新数据目录显示
        if hasattr(self, 'data_dir_label'):
            self.data_dir_label.setText(str(self.system.base_path))
        
        # 更新最近活动
        self.recent_list.clear()
        for activity in stats['recent_activity']:
            item_text = f"{activity['date']} - {activity['company']} - {activity['product']}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, activity['id'])  # 存储记录ID
            self.recent_list.addItem(item)
        
        # 更新统计页面
        self.update_statistics_display(stats)
        
        # 加载记录表格
        self.refresh_records_table()
        
        self.status_bar.showMessage(f"已加载 {stats['total_records']} 条记录")
    
    def update_statistics_display(self, stats):
        """更新统计显示"""
        # 更新统计概览
        self.total_stats.setText(str(stats['total_records']))
        self.companies_stats.setText(str(stats['total_companies']))
        self.products_stats.setText(str(stats['total_products']))
        self.size_stats.setText(self.system._format_size(stats['total_size']))
        
        # 计算最早和最晚记录
        if self.system.records:
            dates = [r['shipment_date'] for r in self.system.records]
            self.earliest_stats.setText(min(dates))
            self.latest_stats.setText(max(dates))
        else:
            self.earliest_stats.setText("--")
            self.latest_stats.setText("--")
        
        # 更新分布统计
        self.update_distribution_display(stats)
    
    def update_distribution_display(self, stats):
        """更新分布统计显示"""
        # 按公司分布
        company_text = ""
        for company, count in sorted(stats['by_company'].items(), key=lambda x: x[1], reverse=True):
            company_text += f"{company}: {count} 条\n"
        self.company_distribution.setText(company_text)
        
        # 按产品分布
        product_text = ""
        for product, count in sorted(stats['by_product'].items(), key=lambda x: x[1], reverse=True):
            product_text += f"{product}: {count} 条\n"
        self.product_distribution.setText(product_text)
        
        # 按月分布
        month_text = ""
        for month, count in sorted(stats['by_month'].items()):
            month_text += f"{month}: {count} 条\n"
        self.month_distribution.setText(month_text)
    
    def refresh_records_table(self):
        """刷新记录表格"""
        # 获取所有记录
        records = self.system.search_records()
        
        # 设置表格行数
        self.records_table.setRowCount(len(records))
        
        # 填充表格数据
        for row, record in enumerate(records):
            # ID
            self.records_table.setItem(row, 0, QTableWidgetItem(str(record['id'])))
            
            # 出货日期
            self.records_table.setItem(row, 1, QTableWidgetItem(record['shipment_date']))
            
            # 公司名称
            self.records_table.setItem(row, 2, QTableWidgetItem(record['company_name']))
            
            # 产品名称
            self.records_table.setItem(row, 3, QTableWidgetItem(record['product_name']))
            
            # 版本
            self.records_table.setItem(row, 4, QTableWidgetItem(record['product_version']))
            
            # 创建时间
            self.records_table.setItem(row, 5, QTableWidgetItem(record['created_at']))
            
            # 图片列
            if record.get('images') and len(record['images']) > 0:
                image_count = len(record['images'])
                image_item = QTableWidgetItem(f"📷 {image_count}张")
                image_item.setToolTip(f"包含{image_count}张图片")
                self.records_table.setItem(row, 6, image_item)
            else:
                self.records_table.setItem(row, 6, QTableWidgetItem("无"))
            
            # 操作按钮（合并查看、编辑、删除按钮）
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(0, 0, 0, 0)
            
            view_btn = QPushButton("查看")
            view_btn.setStyleSheet("padding: 2px 5px; font-size: 12px; background-color: #3498db; color: white;")
            view_btn.clicked.connect(lambda checked, r=record: self.view_record(r))
            
            edit_btn = QPushButton("编辑")
            edit_btn.setStyleSheet("padding: 2px 5px; font-size: 12px; background-color: #2ecc71; color: white;")
            edit_btn.clicked.connect(lambda checked, r=record: self.edit_record(r))
            
            delete_btn = QPushButton("删除")
            delete_btn.setStyleSheet("padding: 2px 5px; font-size: 12px; background-color: #e74c3c; color: white;")
            delete_btn.clicked.connect(lambda checked, r=record: self.delete_record(r))
            
            action_layout.addWidget(view_btn)
            action_layout.addWidget(edit_btn)
            action_layout.addWidget(delete_btn)
            action_layout.addStretch()
            
            self.records_table.setCellWidget(row, 7, action_widget)
    
    def edit_record(self, record):
        """编辑记录 - 修复版，确保源代码正确更新"""
        # 打开编辑对话框
        dialog = EditRecordDialog(record, self)
        
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_data()
            
            try:
                # 检查是否有源代码修改
                old_mainboard_path = self.get_absolute_path(record.get('mainboard_path', ''))
                old_panel_path = self.get_absolute_path(record.get('panel_path', ''))
                new_mainboard_path = data['mainboard_path']
                new_panel_path = data['panel_path']
                
                # 检查路径是否真正改变
                mainboard_changed = False
                panel_changed = False
                
                # 检查主板源代码
                if new_mainboard_path:
                    if not old_mainboard_path or new_mainboard_path != old_mainboard_path:
                        mainboard_changed = True
                elif old_mainboard_path:
                    # 新路径为空，旧路径不为空，表示清空
                    mainboard_changed = True
                
                # 检查面板源代码
                if new_panel_path:
                    if not old_panel_path or new_panel_path != old_panel_path:
                        panel_changed = True
                elif old_panel_path:
                    # 新路径为空，旧路径不为空，表示清空
                    panel_changed = True
                
                # 检查图片是否修改
                old_images = record.get('images', [])
                old_abs_images = []
                for img in old_images:
                    abs_path = self.get_absolute_path(img)
                    if abs_path and os.path.exists(abs_path):
                        old_abs_images.append(abs_path)
                
                images_changed = False
                if len(data['images']) != len(old_abs_images):
                    images_changed = True
                else:
                    # 逐个比较图片路径
                    for i, img_path in enumerate(data['images']):
                        if i >= len(old_abs_images) or img_path != old_abs_images[i]:
                            images_changed = True
                            break
                
                # 检查面板路径是否存在（如果填写了）
                if new_panel_path and panel_changed:
                    if not os.path.exists(new_panel_path):
                        QMessageBox.warning(self, "路径错误", f"面板源代码路径不存在:\n{new_panel_path}")
                        return
                
                # 使用新的完整更新方法
                success = self.system.update_record_complete(
                    record_id=record['id'],
                    company=data['company'],
                    product=data['product'],
                    version=data['version'],
                    date=data['date'],
                    notes=data['notes'],
                    new_mainboard_path=new_mainboard_path if mainboard_changed else None,
                    new_panel_path=new_panel_path if panel_changed else None,
                    new_images=data['images'] if images_changed else None
                )
                
                if success:
                    QMessageBox.information(self, "成功", "记录修改成功！")
                    self.load_data()
                    
                    # 显示更新摘要
                    changes = []
                    if mainboard_changed:
                        if new_mainboard_path:
                            changes.append("主板源代码已更新")
                        else:
                            changes.append("主板源代码已清空")
                    if panel_changed:
                        if new_panel_path:
                            changes.append("面板源代码已更新")
                        else:
                            changes.append("面板源代码已清空")
                    if images_changed:
                        changes.append(f"图片已更新 ({len(data['images'])}张)")
                    
                    if changes:
                        self.status_bar.showMessage(f"已更新: {', '.join(changes)}")
                else:
                    QMessageBox.warning(self, "错误", "修改记录失败！")
                    
            except Exception as e:
                QMessageBox.critical(self, "错误", f"修改记录失败：\n{str(e)}")
    
    def get_absolute_path(self, relative_path):
        """将相对路径转换为绝对路径"""
        if not relative_path:
            return ""
        
        try:
            base_path = self.system.base_path
            full_path = base_path / relative_path
            return str(full_path) if full_path.exists() else ""
        except:
            return ""
    
    def search_records(self):
        """搜索记录"""
        # 构建过滤器
        filters = {}
        
        company = self.company_filter.text().strip()
        if company:
            filters['company'] = company
        
        product = self.product_filter.text().strip()
        if product:
            filters['product'] = product
        
        filters['start_date'] = self.start_date_filter.date().toString("yyyy-MM-dd")
        filters['end_date'] = self.end_date_filter.date().toString("yyyy-MM-dd")
        
        # 排序设置
        sort_map = {
            "出货日期": "shipment_date",
            "公司名称": "company_name",
            "产品名称": "product_name",
            "创建时间": "created_at"
        }
        filters['sort_by'] = sort_map.get(self.sort_combo.currentText(), 'shipment_date')
        filters['sort_order'] = 'desc' if self.sort_order_combo.currentText() == "降序" else 'asc'
        
        # 执行搜索
        records = self.system.search_records(filters)
        
        # 更新表格
        self.records_table.setRowCount(len(records))
        for row, record in enumerate(records):
            self.records_table.setItem(row, 0, QTableWidgetItem(str(record['id'])))
            self.records_table.setItem(row, 1, QTableWidgetItem(record['shipment_date']))
            self.records_table.setItem(row, 2, QTableWidgetItem(record['company_name']))
            self.records_table.setItem(row, 3, QTableWidgetItem(record['product_name']))
            self.records_table.setItem(row, 4, QTableWidgetItem(record['product_version']))
            self.records_table.setItem(row, 5, QTableWidgetItem(record['created_at']))
            
            if record.get('images') and len(record['images']) > 0:
                image_count = len(record['images'])
                self.records_table.setItem(row, 6, QTableWidgetItem(f"📷 {image_count}张"))
            else:
                self.records_table.setItem(row, 6, QTableWidgetItem("无"))
        
        self.status_bar.showMessage(f"找到 {len(records)} 条记录")
    
    def reset_filters(self):
        """重置过滤器"""
        self.company_filter.clear()
        self.product_filter.clear()
        self.start_date_filter.setDate(QDate.currentDate().addMonths(-1))
        self.end_date_filter.setDate(QDate.currentDate())
        self.sort_combo.setCurrentIndex(0)
        self.sort_order_combo.setCurrentIndex(1)
        
        self.refresh_records_table()
    
    def view_record(self, record):
        """查看记录详情"""
        dialog = QDialog(self)
        dialog.setWindowTitle(f"记录详情 - ID: {record['id']}")
        dialog.resize(700, 500)
        
        layout = QVBoxLayout()
        
        # 创建滚动区域
        scroll_area = QScrollArea()
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        
        # 显示记录信息
        info_text = f"""
        <h3>出货记录详情</h3>
        <table border="0" cellspacing="10">
        <tr><td><b>记录ID:</b></td><td>{record['id']}</td></tr>
        <tr><td><b>出货日期:</b></td><td>{record['shipment_date']}</td></tr>
        <tr><td><b>公司名称:</b></td><td>{record['company_name']}</td></tr>
        <tr><td><b>产品名称:</b></td><td>{record['product_name']}</td></tr>
        <tr><td><b>产品版本:</b></td><td>{record['product_version']}</td></tr>
        <tr><td><b>创建时间:</b></td><td>{record['created_at']}</td></tr>
        <tr><td><b>更新时间:</b></td><td>{record['updated_at']}</td></tr>
        <tr><td><b>主板源代码:</b></td><td>{record['mainboard_path']}</td></tr>
        <tr><td><b>面板源代码:</b></td><td>{record['panel_path'] if record['panel_path'] else '无'}</td></tr>
        <tr><td><b>文件夹:</b></td><td>{record['folder_path']}</td></tr>
        </table>
        """
        
        info_label = QLabel(info_text)
        info_label.setWordWrap(True)
        scroll_layout.addWidget(info_label)
        
        # 显示备注
        if record.get('notes'):
            notes_group = QGroupBox("备注")
            notes_layout = QVBoxLayout()
            notes_text = QLabel(record['notes'])
            notes_text.setWordWrap(True)
            notes_text.setStyleSheet("padding: 10px;")
            notes_layout.addWidget(notes_text)
            notes_group.setLayout(notes_layout)
            scroll_layout.addWidget(notes_group)
        
        # 显示图片
        if record.get('images') and len(record['images']) > 0:
            images_group = QGroupBox(f"图片附件 ({len(record['images'])}张)")
            images_layout = QVBoxLayout()
            
            for img_path in record['images']:
                try:
                    full_img_path = self.system.base_path / img_path
                    if full_img_path.exists():
                        # 创建图片标签
                        img_label = QLabel()
                        pixmap = QPixmap(str(full_img_path))
                        # 缩放图片以适应显示
                        if pixmap.width() > 600 or pixmap.height() > 400:
                            pixmap = pixmap.scaled(600, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                        img_label.setPixmap(pixmap)
                        img_label.setAlignment(Qt.AlignCenter)
                        images_layout.addWidget(img_label)
                        
                        # 添加文件名
                        file_label = QLabel(f"文件: {os.path.basename(img_path)}")
                        file_label.setAlignment(Qt.AlignCenter)
                        images_layout.addWidget(file_label)
                except Exception as e:
                    error_label = QLabel(f"无法加载图片: {img_path}")
                    error_label.setStyleSheet("color: red;")
                    images_layout.addWidget(error_label)
            
            images_group.setLayout(images_layout)
            scroll_layout.addWidget(images_group)
        
        scroll_layout.addStretch()
        
        # 设置滚动区域
        scroll_content.setLayout(scroll_layout)
        scroll_area.setWidget(scroll_content)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        # 按钮
        button_box = QDialogButtonBox()
        close_btn = button_box.addButton("关闭", QDialogButtonBox.RejectRole)
        close_btn.clicked.connect(dialog.reject)
        
        # 打开文件夹按钮
        open_folder_btn = QPushButton("打开文件夹")
        open_folder_btn.clicked.connect(lambda: self.open_record_folder(record))
        button_box.addButton(open_folder_btn, QDialogButtonBox.ActionRole)
        
        layout.addWidget(button_box)
        
        dialog.setLayout(layout)
        dialog.exec_()
    
    def open_record_folder(self, record):
        """打开记录文件夹"""
        folder_path = self.system.base_path / record['folder_path']
        if folder_path.exists():
            if sys.platform == "win32":
                os.startfile(folder_path)
            elif sys.platform == "darwin":
                os.system(f"open '{folder_path}'")
            else:
                os.system(f"xdg-open '{folder_path}'")
        else:
            QMessageBox.warning(self, "错误", "文件夹不存在！")
    
    def delete_record(self, record):
        """删除记录"""
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除记录 {record['id']} 吗？\n"
            f"公司: {record['company_name']}\n"
            f"产品: {record['product_name']}\n\n"
            "此操作将删除相关文件夹，且不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            success = self.system.delete_record(record['id'])
            if success:
                QMessageBox.information(self, "成功", "记录已删除！")
                self.load_data()
            else:
                QMessageBox.warning(self, "错误", "删除记录失败！")
    
    def delete_selected(self):
        """删除选中的记录"""
        selected_rows = set()
        for item in self.records_table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "提示", "请先选择要删除的记录！")
            return
        
        # 确认删除
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除选中的 {len(selected_rows)} 条记录吗？\n"
            "此操作将删除相关文件夹，且不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            deleted_count = 0
            for row in sorted(selected_rows, reverse=True):
                record_id = int(self.records_table.item(row, 0).text())
                if self.system.delete_record(record_id):
                    deleted_count += 1
            
            QMessageBox.information(self, "完成", f"已删除 {deleted_count} 条记录！")
            self.load_data()
    
    def export_data(self):
        """导出数据"""
        # 选择保存路径
        options = QFileDialog.Options()
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出数据", 
            f"shipment_export_{datetime.now().strftime('%Y%m%d')}.csv",
            "CSV Files (*.csv)", options=options
        )
        
        if file_path:
            try:
                success = self.system.export_to_csv(file_path)
                if success:
                    QMessageBox.information(self, "成功", f"数据已导出到：\n{file_path}")
                else:
                    QMessageBox.warning(self, "错误", "导出数据失败！")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败：\n{str(e)}")
    
    def export_selected(self):
        """导出选中的记录"""
        selected_rows = set()
        for item in self.records_table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "提示", "请先选择要导出的记录！")
            return
        
        # 选择保存路径
        options = QFileDialog.Options()
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出选中记录", 
            f"shipment_selected_{datetime.now().strftime('%Y%m%d')}.csv",
            "CSV Files (*.csv)", options=options
        )
        
        if file_path:
            try:
                # 获取选中的记录
                selected_records = []
                for row in selected_rows:
                    record_id = int(self.records_table.item(row, 0).text())
                    for record in self.system.records:
                        if record['id'] == record_id:
                            selected_records.append(record)
                            break
                
                # 导出选中的记录
                fieldnames = ['id', 'shipment_date', 'company_name', 'product_name', 
                             'product_version', 'mainboard_path', 'panel_path', 'notes', 
                             'created_at', 'updated_at', 'folder_path', 'images']
                
                with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    for record in selected_records:
                        row = {field: record.get(field, '') for field in fieldnames}
                        # 将图片列表转换为字符串
                        if 'images' in row and isinstance(row['images'], list):
                            row['images'] = ';'.join(row['images'])
                        writer.writerow(row)
                
                QMessageBox.information(self, "成功", f"已导出 {len(selected_records)} 条记录到：\n{file_path}")
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败：\n{str(e)}")
    
    def backup_data(self):
        """备份数据"""
        # 获取备份设置
        backup_settings = self.system.get_backup_settings()
        backup_dir = backup_settings.get('backup_dir', '')
        
        if not backup_dir or not os.path.exists(backup_dir):
            # 如果没有设置备份目录，让用户选择
            backup_dir = QFileDialog.getExistingDirectory(self, "选择备份目录")
            if not backup_dir:
                return
        
        try:
            # 获取保留天数设置
            keep_days = None
            if not backup_settings.get('keep_forever', False):
                keep_days = backup_settings.get('keep_days', 30)
            
            # 在工作线程中执行备份
            self.status_bar.showMessage("正在备份数据...")
            
            # 创建进度对话框
            self.progress_dialog = QMessageBox(self)
            self.progress_dialog.setWindowTitle("备份数据")
            self.progress_dialog.setText("正在备份数据，请稍候...")
            self.progress_dialog.setStandardButtons(QMessageBox.NoButton)
            
            # 创建一个定时器来强制关闭对话框（作为备用方案）
            self.backup_timeout_timer = QTimer()
            self.backup_timeout_timer.setSingleShot(True)
            self.backup_timeout_timer.timeout.connect(self.force_close_backup_dialog)
            self.backup_timeout_timer.start(30000)  # 30秒超时
            
            # 在工作线程中执行
            self.worker_thread = WorkerThread(self.system.backup_data, backup_dir, keep_days)
            self.worker_thread.finished.connect(self.on_backup_finished)
            self.worker_thread.error.connect(self.on_backup_error)
            self.worker_thread.start()
            
            # 显示进度对话框（非模态）
            self.progress_dialog.show()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"备份失败：\n{str(e)}")
    
    def on_backup_finished(self, backup_path):
        """备份完成"""
        # 停止超时定时器
        if hasattr(self, 'backup_timeout_timer'):
            self.backup_timeout_timer.stop()
        
        # 确保对话框关闭
        if hasattr(self, 'progress_dialog'):
            try:
                self.progress_dialog.close()
                self.progress_dialog.deleteLater()
            except:
                pass
        
        QMessageBox.information(self, "成功", f"数据备份完成！\n备份位置：\n{backup_path}")
        self.status_bar.showMessage("备份完成")
    
    def on_backup_error(self, error_msg):
        """备份出错"""
        # 停止超时定时器
        if hasattr(self, 'backup_timeout_timer'):
            self.backup_timeout_timer.stop()
        
        # 确保对话框关闭
        if hasattr(self, 'progress_dialog'):
            try:
                self.progress_dialog.close()
                self.progress_dialog.deleteLater()
            except:
                pass
        
        QMessageBox.critical(self, "错误", f"备份失败：\n{error_msg}")
        self.status_bar.showMessage("备份失败")

    def force_close_backup_dialog(self):
        """强制关闭备份对话框（超时处理）"""
        if hasattr(self, 'progress_dialog') and self.progress_dialog.isVisible():
            try:
                self.progress_dialog.close()
                self.progress_dialog.deleteLater()
                QMessageBox.warning(self, "超时", "备份操作超时，请检查系统状态")
            except:
                pass
        
        # 停止工作线程（如果还在运行）
        if hasattr(self, 'worker_thread') and self.worker_thread.isRunning():
            self.worker_thread.terminate()
            self.worker_thread.wait()
    
    def change_data_dir(self):
        """修改数据目录"""
        dialog = ChangeDataDirDialog(str(self.system.base_path), self)
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_data()
            new_dir = data['new_dir']
            
            try:
                # 设置新的数据目录
                self.system.set_data_dir(new_dir)
                
                # 更新UI
                self.load_data()
                
                QMessageBox.information(self, "成功", f"数据目录已修改为：\n{new_dir}")
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"修改数据目录失败：\n{str(e)}")
    
    def show_backup_settings(self):
        """显示备份设置"""
        current_settings = self.system.get_backup_settings()
        dialog = BackupSettingsDialog(current_settings, self)
        
        if dialog.exec_() == QDialog.Accepted:
            new_settings = dialog.get_settings()
            
            # 验证备份目录
            if new_settings['auto_backup'] and not new_settings['backup_dir']:
                QMessageBox.warning(self, "警告", "启用自动备份需要设置备份目录！")
                return
            
            # 保存设置
            self.system.save_backup_settings(new_settings)
            
            QMessageBox.information(self, "成功", "备份设置已保存！")
    
    def refresh_data(self):
        """刷新数据"""
        self.load_data()
        self.status_bar.showMessage("数据已刷新")
    
    def closeEvent(self, event):
        """关闭事件"""
        reply = QMessageBox.question(
            self, "确认退出",
            "确定要退出程序吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()

    def backup_data(self):
        """备份数据 - 增强版，支持压缩备份"""
        # 获取备份设置
        backup_settings = self.system.get_backup_settings()
        backup_dir = backup_settings.get('backup_dir', '')
        
        if not backup_dir or not os.path.exists(backup_dir):
            # 如果没有设置备份目录，让用户选择
            backup_dir = QFileDialog.getExistingDirectory(self, "选择备份目录")
            if not backup_dir:
                return
        
        try:
            # 获取备份设置
            compress_type = backup_settings.get('compress_type', 'zip')
            keep_days = None
            if not backup_settings.get('keep_forever', False):
                keep_days = backup_settings.get('keep_days', 30)
            
            # 显示备份选项对话框
            dialog = BackupOptionsDialog(backup_settings, self)
            if dialog.exec_() == QDialog.Accepted:
                options = dialog.get_options()
                compress_type = options.get('compress_type', compress_type)
                
                # 在工作线程中执行备份
                self.status_bar.showMessage("正在备份数据...")
                
                # 创建进度对话框
                self.progress_dialog = QMessageBox(self)
                self.progress_dialog.setWindowTitle("备份数据")
                self.progress_dialog.setText("正在压缩并备份数据，请稍候...")
                self.progress_dialog.setStandardButtons(QMessageBox.NoButton)
                
                # 创建一个定时器来强制关闭对话框（作为备用方案）
                self.backup_timeout_timer = QTimer()
                self.backup_timeout_timer.setSingleShot(True)
                self.backup_timeout_timer.timeout.connect(self.force_close_backup_dialog)
                self.backup_timeout_timer.start(120000)  # 压缩可能需要更长时间，设为120秒
                
                # 在工作线程中执行
                self.worker_thread = WorkerThread(self.system.backup_data, backup_dir, keep_days, compress_type)
                self.worker_thread.finished.connect(self.on_backup_finished)
                self.worker_thread.error.connect(self.on_backup_error)
                self.worker_thread.start()
                
                # 显示进度对话框（非模态）
                self.progress_dialog.show()
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"备份失败：\n{str(e)}")

def main():
    """主函数"""
    # 创建应用
    app = QApplication(sys.argv)
    
    # 设置应用样式
    app.setStyle('Fusion')
    
    # 创建并显示主窗口
    window = MainWindow()
    window.show()
    
    # 运行应用
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
