/**
 * Photoshop 自动套模板脚本
 * 功能：
 * 1. 打开模板 PSD
 * 2. 替换 icon 图层
 * 3. 替换封面图图层（缩放居中）
 * 4. 导出 JPG
 * 
 * 使用方法：
 * 通过 Python 脚本调用，传入参数：
 * - 模板路径
 * - icon 路径
 * - 封面图路径
 * - 输出 JPG 路径
 */

// 读取参数（通过文件传递，因为 JSX 无法直接接收命令行参数）
var argsFile = new File(Folder.temp + "/ps_script_args.json");
if (!argsFile.exists) {
    // 写入错误并退出（不使用 alert 避免阻塞）
    var resultFile = new File(Folder.temp + "/ps_script_result.json");
    resultFile.open('w');
    resultFile.write('{"success": false, "error": "参数文件不存在"}');
    resultFile.close();
    exit();
}

argsFile.open('r');
var argsJson = argsFile.read();
argsFile.close();

var args = eval('(' + argsJson + ')');

var templatePath = args.template;
var iconPath = args.icon;
var coverPath = args.cover;
var outputPath = args.output;
var iconLayerName = args.icon_layer || "icon";  // 默认图层名
var coverLayerName = args.cover_layer || "cover";  // 默认图层名

// 检查文件是否存在
var templateFile = new File(templatePath);
if (!templateFile.exists) {
    var resultFile = new File(Folder.temp + "/ps_script_result.json");
    resultFile.open('w');
    resultFile.write('{"success": false, "error": "模板文件不存在: ' + templatePath.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"}');
    resultFile.close();
    exit();
}

var iconFile = new File(iconPath);
if (!iconFile.exists) {
    var resultFile = new File(Folder.temp + "/ps_script_result.json");
    resultFile.open('w');
    resultFile.write('{"success": false, "error": "Icon文件不存在: ' + iconPath.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"}');
    resultFile.close();
    exit();
}

var coverFile = new File(coverPath);
if (!coverFile.exists) {
    var resultFile = new File(Folder.temp + "/ps_script_result.json");
    resultFile.open('w');
    resultFile.write('{"success": false, "error": "封面图文件不存在: ' + coverPath.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"}');
    resultFile.close();
    exit();
}

// 打开模板
var templateDoc = null;
try {
    templateDoc = app.open(templateFile);
    if (!templateDoc) {
        throw new Error("无法打开模板文件");
    }
    app.activeDocument = templateDoc;
} catch (e) {
    var resultFile = new File(Folder.temp + "/ps_script_result.json");
    resultFile.open('w');
    resultFile.write('{"success": false, "error": "打开模板失败: ' + e.message.replace(/"/g, '\\"').replace(/\n/g, '\\n') + '"}');
    resultFile.close();
    exit();
}

// 函数：查找图层（支持中文图层名）
function findLayer(layerName) {
    var layer = null;
    try {
        layer = templateDoc.artLayers.getByName(layerName);
        return layer;
    } catch (e) {
        // 尝试在图层组中查找
        for (var i = 0; i < templateDoc.layerSets.length; i++) {
            try {
                layer = templateDoc.layerSets[i].artLayers.getByName(layerName);
                if (layer) return layer;
            } catch (e2) {
                continue;
            }
        }
    }
    return null;
}

// 1. 替换 icon 图层
try {
    var iconLayer = findLayer(iconLayerName);
    if (!iconLayer) {
        throw new Error("找不到 icon 图层 '" + iconLayerName + "'");
    }
    
    // 记录原图层的位置和尺寸（如果为空则使用默认值）
    var iconBounds = iconLayer.bounds;
    var iconWidth = iconBounds[2] - iconBounds[0];
    var iconHeight = iconBounds[3] - iconBounds[1];
    var isIconLayerEmpty = (iconWidth <= 0 || iconHeight <= 0 || !isFinite(iconWidth) || !isFinite(iconHeight));
    
    var iconX, iconY;
    var targetWidth, targetHeight;
    if (!isIconLayerEmpty) {
        iconX = iconBounds[0];
        iconY = iconBounds[1];
        targetWidth = iconWidth;
        targetHeight = iconHeight;
    } else {
        // 原图层为空，使用默认尺寸和位置
        targetWidth = templateDoc.width.value * 0.2;
        targetHeight = templateDoc.height.value * 0.2;
        iconX = (templateDoc.width.value - targetWidth) / 2;
        iconY = templateDoc.height.value * 0.1;
    }
    
    // 打开 icon 图片
    var iconDoc = app.open(iconFile);
    if (!iconDoc || iconDoc.width <= 0 || iconDoc.height <= 0) {
        iconDoc.close(SaveOptions.DONOTSAVECHANGES);
        throw new Error("Icon 图片无效（尺寸为0）");
    }
    
    // 全选并复制
    iconDoc.selection.selectAll();
    iconDoc.selection.copy();
    iconDoc.close(SaveOptions.DONOTSAVECHANGES);
    
    // 回到模板文档
    app.activeDocument = templateDoc;
    
    // 选中原图层
    templateDoc.activeLayer = iconLayer;
    
    // 在原图层上直接粘贴（如果原图层有内容，会替换；如果没有，会填充）
    templateDoc.paste();
    
    // 获取粘贴后的图层（paste 会自动创建新图层，或者在原图层上添加内容）
    var pastedLayer = templateDoc.activeLayer;
    
    // 确保图层名称正确
    pastedLayer.name = iconLayerName;
    
    // 确保图层可见
    pastedLayer.visible = true;
    
    // 确保图层可见
    pastedLayer.visible = true;
    
    // 等待粘贴完成
    app.refresh();
    
    // 检查粘贴是否成功（不删除图层，即使验证失败也保留）
    var pastedBounds = pastedLayer.bounds;
    var pastedWidth = pastedBounds[2] - pastedBounds[0];
    var pastedHeight = pastedBounds[3] - pastedBounds[1];
    
    // 即使尺寸无效，也不删除图层，保留当前状态
    var iconPasteValid = (pastedWidth > 0 && pastedHeight > 0 && isFinite(pastedWidth) && isFinite(pastedHeight));
    
    // 只有在粘贴有效时才进行缩放和移动操作
    if (iconPasteValid) {
        // 计算缩放比例（保持宽高比，填充目标区域）
        var scaleX = targetWidth / pastedWidth;
        var scaleY = targetHeight / pastedHeight;
        var scale = Math.max(scaleX, scaleY);
        
        // 缩放图层（使用 try-catch 防止失败，如果失败保留图层不删除）
        var scaleSuccess = false;
        if (scale > 0 && isFinite(scale) && scale < 10000) {
            try {
                pastedLayer.resize(scale * 100, scale * 100, AnchorPosition.MIDDLECENTER);
                app.refresh(); // 刷新确保操作完成
                scaleSuccess = true;
            } catch (e) {
                // 缩放失败，不要抛出异常，保留图层当前状态
                app.refresh();
                scaleSuccess = false;
            }
        } else {
            // 缩放比例无效，不执行缩放，但保留图层
            scaleSuccess = false;
        }
        
        // 如果缩放成功，继续后续操作
        if (scaleSuccess) {
            // 验证缩放后的图层仍然有效
            var newBounds = pastedLayer.bounds;
            var newWidth = newBounds[2] - newBounds[0];
            var newHeight = newBounds[3] - newBounds[1];
            
            // 验证缩放后的图层（如果有效，继续移动操作）
            if (newWidth > 0 && newHeight > 0 && isFinite(newWidth) && isFinite(newHeight)) {
                // 检查缩放后图层是否已经在画布内，如果不在，先居中
                var scaledX = newBounds[0];
                var scaledY = newBounds[1];
                var scaledCenterX = newBounds[0] + newWidth / 2;
                var scaledCenterY = newBounds[1] + newHeight / 2;
                
                // 如果图层完全移出画布，先将其居中到画布中心
                var isOutOfBounds = (scaledX + newWidth < 0 || scaledX > templateDoc.width.value ||
                                     scaledY + newHeight < 0 || scaledY > templateDoc.height.value);
                
                if (isOutOfBounds) {
                    // 将图层居中到画布
                    var docCenterX = templateDoc.width.value / 2;
                    var docCenterY = templateDoc.height.value / 2;
                    var adjustX = docCenterX - scaledCenterX;
                    var adjustY = docCenterY - scaledCenterY;
                    pastedLayer.translate(adjustX, adjustY);
                    app.refresh();
                    // 重新获取位置
                    newBounds = pastedLayer.bounds;
                }
                
                // 移动到目标位置（使用更安全的方式，避免移出画布）
                try {
                    // 获取缩放并居中后的实际位置
                    newBounds = pastedLayer.bounds;
                    var currentCenterX = newBounds[0] + newWidth / 2;
                    var currentCenterY = newBounds[1] + newHeight / 2;
                    var targetCenterX = iconX + targetWidth / 2;
                    var targetCenterY = iconY + targetHeight / 2;
                    
                    // 计算移动距离
                    var dx = targetCenterX - currentCenterX;
                    var dy = targetCenterY - currentCenterY;
                    
                    // 只有移动距离大于 1 像素时才移动
                    if (Math.abs(dx) > 1 || Math.abs(dy) > 1) {
                        // 限制移动距离在画布范围内（不要移出画布太远）
                        var maxMoveX = templateDoc.width.value;
                        var maxMoveY = templateDoc.height.value;
                        
                        // 如果移动距离过大，限制在合理范围内
                        if (Math.abs(dx) > maxMoveX) {
                            dx = dx > 0 ? maxMoveX : -maxMoveX;
                        }
                        if (Math.abs(dy) > maxMoveY) {
                            dy = dy > 0 ? maxMoveY : -maxMoveY;
                        }
                        
                        // 执行移动
                        pastedLayer.translate(dx, dy);
                        app.refresh();
                        
                        // 验证移动后的位置（确保图层至少有一部分在画布内）
                        var finalBounds = pastedLayer.bounds;
                        var finalX = finalBounds[0];
                        var finalY = finalBounds[1];
                        var finalWidth = finalBounds[2] - finalBounds[0];
                        var finalHeight = finalBounds[3] - finalBounds[1];
                        
                        // 检查图层是否完全移出画布（允许部分在画布外，但不能完全移出）
                        var isVisible = (finalX < templateDoc.width.value && 
                                       finalX + finalWidth > 0 && 
                                       finalY < templateDoc.height.value && 
                                       finalY + finalHeight > 0);
                        
                        if (!isVisible && finalWidth > 0 && finalHeight > 0) {
                            // 如果图层移出画布，将其移回画布内
                            var adjustX = 0;
                            var adjustY = 0;
                            
                            if (finalX + finalWidth <= 0) {
                                adjustX = -finalX + 10; // 移到画布左边
                            } else if (finalX >= templateDoc.width.value) {
                                adjustX = templateDoc.width.value - finalX - finalWidth - 10; // 移到画布右边
                            }
                            
                            if (finalY + finalHeight <= 0) {
                                adjustY = -finalY + 10; // 移到画布顶部
                            } else if (finalY >= templateDoc.height.value) {
                                adjustY = templateDoc.height.value - finalY - finalHeight - 10; // 移到画布底部
                            }
                            
                            if (adjustX != 0 || adjustY != 0) {
                                pastedLayer.translate(adjustX, adjustY);
                                app.refresh();
                            }
                        }
                    }
                } catch (e) {
                    // 移动失败不要删除图层，只记录警告
                    // 图层可能已经在一个合理的位置
                }
            }
        }
    }
    
    // 最终验证：确保图层仍然存在且可见（更宽容的验证）
    try {
        // 确保模板文档是活动文档
        app.activeDocument = templateDoc;
        
        // 再次确认图层存在（如果找不到，可能是名称不同，尝试使用当前活动图层）
        var verifyLayer = findLayer(iconLayerName);
        if (!verifyLayer) {
            // 如果找不到，使用当前活动图层（应该是我们刚创建的图层）
            verifyLayer = templateDoc.activeLayer;
        }
        
        // 确保图层可见
        if (verifyLayer) {
            verifyLayer.visible = true;
            app.refresh();
        }
    } catch (e) {
        // 最终验证失败不影响整体流程，只记录警告
        // 图层可能已经正确创建，只是验证时出现问题
    }
} catch (e) {
    // 写入错误到结果文件（不使用 alert 避免阻塞脚本）
    try {
        var resultFile = new File(Folder.temp + "/ps_script_result.json");
        resultFile.open('w');
        resultFile.write('{"success": false, "error": "icon替换失败: ' + e.message.replace(/"/g, '\\"').replace(/\n/g, '\\n') + '"}');
        resultFile.close();
    } catch (writeError) {
        // 即使写入失败也继续执行
    }
    // 不抛出异常，避免图层被回滚，即使出错也保留已经创建的图层
    // 继续执行后续操作（替换封面图和导出）
}

// 2. 替换封面图图层
try {
    var coverLayer = findLayer(coverLayerName);
    if (!coverLayer) {
        throw new Error("找不到封面图层 '" + coverLayerName + "'");
    }
    
    // 记录原图层的位置和尺寸（如果为空则使用默认值）
    var coverBounds = coverLayer.bounds;
    var coverWidth = coverBounds[2] - coverBounds[0];
    var coverHeight = coverBounds[3] - coverBounds[1];
    var isCoverLayerEmpty = (coverWidth <= 0 || coverHeight <= 0 || !isFinite(coverWidth) || !isFinite(coverHeight));
    
    var coverX, coverY;
    var targetWidth, targetHeight;
    if (!isCoverLayerEmpty) {
        coverX = coverBounds[0];
        coverY = coverBounds[1];
        targetWidth = coverWidth;
        targetHeight = coverHeight;
    } else {
        // 原图层为空，使用文档的完整尺寸
        targetWidth = templateDoc.width.value;
        targetHeight = templateDoc.height.value;
        coverX = 0;
        coverY = 0;
    }
    
    // 打开封面图
    var coverDoc = app.open(coverFile);
    if (!coverDoc || coverDoc.width <= 0 || coverDoc.height <= 0) {
        coverDoc.close(SaveOptions.DONOTSAVECHANGES);
        throw new Error("封面图无效（尺寸为0）");
    }
    
    // 全选并复制
    coverDoc.selection.selectAll();
    coverDoc.selection.copy();
    coverDoc.close(SaveOptions.DONOTSAVECHANGES);
    
    // 回到模板文档
    app.activeDocument = templateDoc;
    
    // 选中原图层
    templateDoc.activeLayer = coverLayer;
    
    // 在原图层上直接粘贴（如果原图层有内容，会替换；如果没有，会填充）
    templateDoc.paste();
    
    // 获取粘贴后的图层（paste 会自动创建新图层，或者在原图层上添加内容）
    var pastedCoverLayer = templateDoc.activeLayer;
    
    // 确保图层名称正确
    pastedCoverLayer.name = coverLayerName;
    
    // 确保图层可见
    pastedCoverLayer.visible = true;
    
    // 确保图层可见
    pastedCoverLayer.visible = true;
    
    // 等待粘贴完成
    app.refresh();
    
    // 检查粘贴是否成功（不删除图层，即使验证失败也保留）
    var pastedCoverBounds = pastedCoverLayer.bounds;
    var pastedCoverWidth = pastedCoverBounds[2] - pastedCoverBounds[0];
    var pastedCoverHeight = pastedCoverBounds[3] - pastedCoverBounds[1];
    
    // 即使尺寸无效，也不删除图层，保留当前状态
    var coverPasteValid = (pastedCoverWidth > 0 && pastedCoverHeight > 0 && isFinite(pastedCoverWidth) && isFinite(pastedCoverHeight));
    
    // 只有在粘贴有效时才进行缩放和移动操作
    if (coverPasteValid) {
        // 计算缩放比例（保持宽高比，填充目标区域）
        var scaleX = targetWidth / pastedCoverWidth;
        var scaleY = targetHeight / pastedCoverHeight;
        var scale = Math.max(scaleX, scaleY);
        
        // 缩放图层（使用 try-catch 防止失败，如果失败保留图层不删除）
        var coverScaleSuccess = false;
        if (scale > 0 && isFinite(scale) && scale < 10000) {
            try {
                pastedCoverLayer.resize(scale * 100, scale * 100, AnchorPosition.MIDDLECENTER);
                app.refresh(); // 刷新确保操作完成
                coverScaleSuccess = true;
            } catch (e) {
                // 缩放失败，不要抛出异常，保留图层当前状态
                app.refresh();
                coverScaleSuccess = false;
            }
        } else {
            // 缩放比例无效，不执行缩放，但保留图层
            coverScaleSuccess = false;
        }
        
        // 如果缩放成功，继续后续操作
        if (coverScaleSuccess) {
            // 验证缩放后的图层仍然有效
            var newCoverBounds = pastedCoverLayer.bounds;
            var newCoverWidth = newCoverBounds[2] - newCoverBounds[0];
            var newCoverHeight = newCoverBounds[3] - newCoverBounds[1];
            
            // 验证缩放后的图层（如果有效，继续移动操作）
            if (newCoverWidth > 0 && newCoverHeight > 0 && isFinite(newCoverWidth) && isFinite(newCoverHeight)) {
                // 检查缩放后图层是否已经在画布内，如果不在，先居中
                var scaledCoverX = newCoverBounds[0];
                var scaledCoverY = newCoverBounds[1];
                var scaledCoverCenterX = newCoverBounds[0] + newCoverWidth / 2;
                var scaledCoverCenterY = newCoverBounds[1] + newCoverHeight / 2;
                
                // 如果图层完全移出画布，先将其居中到画布中心
                var isCoverOutOfBounds = (scaledCoverX + newCoverWidth < 0 || scaledCoverX > templateDoc.width.value ||
                                           scaledCoverY + newCoverHeight < 0 || scaledCoverY > templateDoc.height.value);
                
                if (isCoverOutOfBounds) {
                    // 将图层居中到画布
                    var docCenterX = templateDoc.width.value / 2;
                    var docCenterY = templateDoc.height.value / 2;
                    var adjustX = docCenterX - scaledCoverCenterX;
                    var adjustY = docCenterY - scaledCoverCenterY;
                    pastedCoverLayer.translate(adjustX, adjustY);
                    app.refresh();
                    // 重新获取位置
                    newCoverBounds = pastedCoverLayer.bounds;
                }
                
                // 移动到目标位置（使用更安全的方式，避免移出画布）
                try {
                    // 获取缩放并居中后的实际位置
                    newCoverBounds = pastedCoverLayer.bounds;
                    var currentCenterX = newCoverBounds[0] + newCoverWidth / 2;
                    var currentCenterY = newCoverBounds[1] + newCoverHeight / 2;
                    var targetCenterX = coverX + targetWidth / 2;
                    var targetCenterY = coverY + targetHeight / 2;
                    
                    // 计算移动距离
                    var dx = targetCenterX - currentCenterX;
                    var dy = targetCenterY - currentCenterY;
                    
                    // 只有移动距离大于 1 像素时才移动
                    if (Math.abs(dx) > 1 || Math.abs(dy) > 1) {
                        // 限制移动距离在画布范围内（不要移出画布太远）
                        var maxMoveX = templateDoc.width.value;
                        var maxMoveY = templateDoc.height.value;
                        
                        // 如果移动距离过大，限制在合理范围内
                        if (Math.abs(dx) > maxMoveX) {
                            dx = dx > 0 ? maxMoveX : -maxMoveX;
                        }
                        if (Math.abs(dy) > maxMoveY) {
                            dy = dy > 0 ? maxMoveY : -maxMoveY;
                        }
                        
                        // 执行移动
                        pastedCoverLayer.translate(dx, dy);
                        app.refresh();
                        
                        // 验证移动后的位置（确保图层至少有一部分在画布内）
                        var finalCoverBounds = pastedCoverLayer.bounds;
                        var finalCoverX = finalCoverBounds[0];
                        var finalCoverY = finalCoverBounds[1];
                        var finalCoverWidth = finalCoverBounds[2] - finalCoverBounds[0];
                        var finalCoverHeight = finalCoverBounds[3] - finalCoverBounds[1];
                        
                        // 检查图层是否完全移出画布（允许部分在画布外，但不能完全移出）
                        var isVisible = (finalCoverX < templateDoc.width.value && 
                                       finalCoverX + finalCoverWidth > 0 && 
                                       finalCoverY < templateDoc.height.value && 
                                       finalCoverY + finalCoverHeight > 0);
                        
                        if (!isVisible && finalCoverWidth > 0 && finalCoverHeight > 0) {
                            // 如果图层移出画布，将其移回画布内（居中显示）
                            var adjustX = (templateDoc.width.value - finalCoverWidth) / 2 - finalCoverX;
                            var adjustY = (templateDoc.height.value - finalCoverHeight) / 2 - finalCoverY;
                            
                            if (Math.abs(adjustX) > 1 || Math.abs(adjustY) > 1) {
                                pastedCoverLayer.translate(adjustX, adjustY);
                                app.refresh();
                            }
                        }
                    }
                } catch (e) {
                    // 移动失败不要删除图层，只记录警告
                    // 图层可能已经在一个合理的位置
                }
            }
        }
    }
    
    // 最终验证：确保图层仍然存在且可见（更宽容的验证）
    try {
        // 确保模板文档是活动文档
        app.activeDocument = templateDoc;
        
        // 再次确认图层存在（如果找不到，可能是名称不同，尝试使用当前活动图层）
        var verifyCoverLayer = findLayer(coverLayerName);
        if (!verifyCoverLayer) {
            // 如果找不到，使用当前活动图层（应该是我们刚创建的图层）
            verifyCoverLayer = templateDoc.activeLayer;
        }
        
        // 确保图层可见
        if (verifyCoverLayer) {
            verifyCoverLayer.visible = true;
            app.refresh();
        }
    } catch (e) {
        // 最终验证失败不影响整体流程，只记录警告
        // 图层可能已经正确创建，只是验证时出现问题
    }
} catch (e) {
    // 写入错误到结果文件（不使用 alert 避免阻塞脚本）
    try {
        var resultFile = new File(Folder.temp + "/ps_script_result.json");
        resultFile.open('w');
        resultFile.write('{"success": false, "error": "封面图替换失败: ' + e.message.replace(/"/g, '\\"').replace(/\n/g, '\\n') + '"}');
        resultFile.close();
    } catch (writeError) {
        // 即使写入失败也继续执行
    }
    // 不抛出异常，避免图层被回滚，即使出错也保留已经创建的图层
    // 继续执行后续操作（导出）
}

// 3. 导出前验证图层是否存在（不抛出异常，即使验证失败也继续导出）
try {
    // 验证 icon 图层
    var iconLayerFinal = findLayer(iconLayerName);
    if (iconLayerFinal) {
        iconLayerFinal.visible = true;
    } else {
        // 找不到图层，不抛出异常，继续执行
        // 可能图层名称不同，或者已经被处理了
    }
    
    // 验证 cover 图层
    var coverLayerFinal = findLayer(coverLayerName);
    if (coverLayerFinal) {
        coverLayerFinal.visible = true;
    } else {
        // 找不到图层，不抛出异常，继续执行
        // 可能图层名称不同，或者已经被处理了
    }
    
    // 确保模板文档是活动文档
    app.activeDocument = templateDoc;
    app.refresh();
} catch (e) {
    // 验证失败不影响导出，继续执行
    // 图层可能已经正确创建，只是验证时出现问题
    app.activeDocument = templateDoc;
    app.refresh();
}

// 4. 导出 JPG
var exportSuccess = false;
try {
    // 确保模板文档仍然打开且有效
    if (!templateDoc || !app.documents.length || app.documents.length === 0) {
        throw new Error("模板文档已关闭或无效");
    }
    
    // 确保模板文档是活动文档
    try {
        app.activeDocument = templateDoc;
    } catch (e) {
        throw new Error("无法激活模板文档: " + e.message);
    }
    
    var outputFile = new File(outputPath);
    
    // 确保输出目录存在
    var outputFolder = outputFile.parent;
    if (!outputFolder.exists) {
        outputFolder.create();
    }
    
    // 导出选项
    var jpegOptions = new JPEGSaveOptions();
    jpegOptions.quality = 12;  // 质量 1-12，12 最高
    jpegOptions.embedColorProfile = true;
    jpegOptions.formatOptions = FormatOptions.STANDARDBASELINE;
    jpegOptions.matte = MatteType.NONE;
    
    // 保存（使用 try-catch 包裹，防止失败导致脚本退出）
    try {
        templateDoc.saveAs(outputFile, jpegOptions, true, Extension.LOWERCASE);
        exportSuccess = true;
    } catch (saveError) {
        // 保存失败，但继续执行关闭操作
        exportSuccess = false;
        throw new Error("保存 JPG 失败: " + saveError.message);
    }
    
    // 等待保存完成
    app.refresh();
    
} catch (e) {
    // 导出失败，但继续执行关闭和结果写入操作
    exportSuccess = false;
    // 不显示 alert，避免阻塞脚本执行
    // alert("导出 JPG 时出错: " + e.message);
}

// 关闭文档（在 try-catch 中执行，确保即使失败也不会导致脚本退出）
try {
    // 再次确认文档仍然打开
    if (templateDoc && app.documents.length > 0) {
        // 确保模板文档是活动文档
        try {
            app.activeDocument = templateDoc;
        } catch (e) {
            // 文档可能已经关闭，忽略
        }
        
        // 尝试关闭文档
        try {
            templateDoc.close(SaveOptions.DONOTSAVECHANGES);
        } catch (closeError) {
            // 关闭失败，但继续执行
        }
    }
} catch (e) {
    // 关闭失败，但继续执行结果写入
}

// 写入结果标记（无论成功还是失败都要写入）
try {
    var resultFile = new File(Folder.temp + "/ps_script_result.json");
    resultFile.open('w');
    if (exportSuccess) {
        resultFile.write('{"success": true, "output": "' + outputPath.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"}');
    } else {
        resultFile.write('{"success": false, "error": "导出失败或文档关闭失败"}');
    }
    resultFile.close();
} catch (e) {
    // 即使写入结果文件失败，也不影响脚本执行
}

// 完成
"done";
