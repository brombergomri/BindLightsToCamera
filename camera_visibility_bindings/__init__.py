bl_info = {
    "name": "Camera Visibility Bindings",
    "author": "Codex",
    "version": (1, 1, 0),
    "blender": (3, 0, 0),
    "location": "Properties > Object/Collection > Camera Visibility",
    "description": "Bind object and collection visibility to the active camera",
    "category": "Object",
}

import bpy
from bpy.app.handlers import persistent
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    IntProperty,
    PointerProperty,
)
from bpy.types import Operator, Panel, PropertyGroup, UIList


_IS_REFRESHING = False


def _is_camera_object(_self, obj):
    return obj is not None and obj.type == "CAMERA"


def _on_rule_change(_self, context):
    scene = context.scene if context else None
    if scene is not None:
        refresh_visibility(scene)


def _iter_valid_cameras(collection):
    for item in collection:
        cam = item.camera
        if cam is not None and cam.type == "CAMERA":
            yield cam


def _get_selected_camera_or_active(obj, scene):
    camera = obj.cvb_camera_picker
    if camera is not None and camera.type == "CAMERA":
        return camera

    camera = scene.camera
    if camera is not None and camera.type == "CAMERA":
        return camera

    return None


def _clear_collection(collection):
    for i in range(len(collection) - 1, -1, -1):
        collection.remove(i)


def _iter_scene_collections(root_collection):
    yield root_collection
    for child in root_collection.children:
        yield from _iter_scene_collections(child)


def _get_single_include_camera(obj):
    if len(obj.cvb_include_cameras) != 1 or len(obj.cvb_exclude_cameras) != 0:
        return None

    cam = obj.cvb_include_cameras[0].camera
    if cam is None or cam.type != "CAMERA":
        return None

    return cam


def _should_hide_for_camera(obj, active_camera):
    if not obj.cvb_enabled:
        return None

    include_cameras = tuple(_iter_valid_cameras(obj.cvb_include_cameras))
    exclude_cameras = tuple(_iter_valid_cameras(obj.cvb_exclude_cameras))

    if active_camera is not None and active_camera in exclude_cameras:
        return True

    if include_cameras:
        if active_camera is None:
            return True
        return active_camera not in include_cameras

    return False


def refresh_visibility(scene):
    global _IS_REFRESHING

    if _IS_REFRESHING or scene is None or not scene.cvb_sync_enabled:
        return

    _IS_REFRESHING = True
    try:
        active_camera = scene.camera

        for obj in scene.objects:
            should_hide = _should_hide_for_camera(obj, active_camera)
            if should_hide is None:
                continue

            try:
                if obj.hide_viewport != should_hide:
                    obj.hide_viewport = should_hide

                if obj.hide_render != should_hide:
                    obj.hide_render = should_hide
            except (AttributeError, RuntimeError):
                continue

        for collection in _iter_scene_collections(scene.collection):
            should_hide = _should_hide_for_camera(collection, active_camera)
            if should_hide is None:
                continue

            try:
                if collection.hide_viewport != should_hide:
                    collection.hide_viewport = should_hide

                if collection.hide_render != should_hide:
                    collection.hide_render = should_hide
            except (AttributeError, RuntimeError):
                continue
    finally:
        _IS_REFRESHING = False


@persistent
def _depsgraph_update_post(scene, _depsgraph):
    refresh_visibility(scene)


@persistent
def _frame_change_post(scene, _depsgraph=None):
    refresh_visibility(scene)


@persistent
def _render_pre(scene):
    refresh_visibility(scene)


@persistent
def _load_post(_dummy):
    scene = bpy.context.scene
    if scene is not None:
        refresh_visibility(scene)


def _register_handler(handler_list, fn):
    if fn not in handler_list:
        handler_list.append(fn)


def _unregister_handler(handler_list, fn):
    if fn in handler_list:
        handler_list.remove(fn)


class CVB_CameraBindingItem(PropertyGroup):
    camera: PointerProperty(
        type=bpy.types.Object,
        poll=_is_camera_object,
        update=_on_rule_change,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )


class CVB_UL_camera_binding_list(UIList):
    def draw_item(
        self,
        _context,
        layout,
        data,
        item,
        _icon,
        _active_data,
        _active_propname,
        _index,
    ):
        if self.layout_type in {"DEFAULT", "COMPACT"}:
            row = layout.row(align=True)
            if item.camera is None:
                row.label(text="<Missing Camera>", icon="ERROR")
            else:
                row.prop(item, "camera", text="", icon="CAMERA_DATA")
                only_cam = _get_single_include_camera(data)
                if only_cam is not None and item.camera == only_cam:
                    row.label(text="**")
        elif self.layout_type == "GRID":
            layout.alignment = "CENTER"
            layout.label(text="", icon="CAMERA_DATA")


class OBJECT_OT_cvb_add_camera_binding(Operator):
    bl_idname = "object.cvb_add_camera_binding"
    bl_label = "Add Camera Binding"
    bl_description = "Add camera to include/exclude list"
    bl_options = {"REGISTER", "UNDO"}

    target: EnumProperty(
        items=(
            ("INCLUDE", "Include", "Object is visible only for included cameras"),
            ("EXCLUDE", "Exclude", "Object is hidden for excluded cameras"),
        )
    )

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        obj = context.object
        scene = context.scene

        camera = _get_selected_camera_or_active(obj, scene)
        if camera is None:
            self.report({"ERROR"}, "Select a camera in the picker (or set an active scene camera)")
            return {"CANCELLED"}

        collection = obj.cvb_include_cameras if self.target == "INCLUDE" else obj.cvb_exclude_cameras
        index_attr = "cvb_include_index" if self.target == "INCLUDE" else "cvb_exclude_index"

        for item in collection:
            if item.camera == camera:
                self.report({"INFO"}, "Camera is already in this list")
                return {"CANCELLED"}

        item = collection.add()
        item.camera = camera
        setattr(obj, index_attr, len(collection) - 1)
        obj.cvb_enabled = True

        refresh_visibility(scene)
        return {"FINISHED"}


class OBJECT_OT_cvb_use_active_scene_camera(Operator):
    bl_idname = "object.cvb_use_active_scene_camera"
    bl_label = "Use Active Camera"
    bl_description = "Set the object camera picker to the active scene camera"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        obj = context.object
        scene = context.scene
        camera = scene.camera

        if camera is None or camera.type != "CAMERA":
            self.report({"ERROR"}, "Scene has no active camera")
            return {"CANCELLED"}

        try:
            obj.cvb_camera_picker = camera
        except RuntimeError:
            self.report({"ERROR"}, "Cannot edit camera picker on this object")
            return {"CANCELLED"}

        refresh_visibility(scene)
        return {"FINISHED"}


class OBJECT_OT_cvb_bind_only_selected_camera(Operator):
    bl_idname = "object.cvb_bind_only_selected_camera"
    bl_label = "Bind Only Selected Camera"
    bl_description = "Make this object visible only for the selected camera"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        obj = context.object
        scene = context.scene
        camera = _get_selected_camera_or_active(obj, scene)

        if camera is None:
            self.report({"ERROR"}, "Select a camera in the picker (or set an active scene camera)")
            return {"CANCELLED"}

        try:
            obj.cvb_enabled = True
            obj.cvb_camera_picker = camera
            _clear_collection(obj.cvb_include_cameras)
            _clear_collection(obj.cvb_exclude_cameras)
            item = obj.cvb_include_cameras.add()
            item.camera = camera
            obj.cvb_include_index = 0
            obj.cvb_exclude_index = 0
        except RuntimeError:
            self.report({"ERROR"}, "Cannot edit bindings on this object")
            return {"CANCELLED"}

        refresh_visibility(scene)
        return {"FINISHED"}


class OBJECT_OT_cvb_remove_camera_binding(Operator):
    bl_idname = "object.cvb_remove_camera_binding"
    bl_label = "Remove Camera Binding"
    bl_description = "Remove selected camera from include/exclude list"
    bl_options = {"REGISTER", "UNDO"}

    target: EnumProperty(items=(("INCLUDE", "Include", ""), ("EXCLUDE", "Exclude", "")))

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        obj = context.object
        scene = context.scene

        collection = obj.cvb_include_cameras if self.target == "INCLUDE" else obj.cvb_exclude_cameras
        index_attr = "cvb_include_index" if self.target == "INCLUDE" else "cvb_exclude_index"

        index = getattr(obj, index_attr)
        if index < 0 or index >= len(collection):
            self.report({"ERROR"}, "No binding selected")
            return {"CANCELLED"}

        collection.remove(index)
        if len(collection) == 0:
            setattr(obj, index_attr, 0)
        else:
            setattr(obj, index_attr, min(index, len(collection) - 1))

        refresh_visibility(scene)
        return {"FINISHED"}


class OBJECT_OT_cvb_cleanup_bindings(Operator):
    bl_idname = "object.cvb_cleanup_camera_bindings"
    bl_label = "Cleanup Bindings"
    bl_description = "Remove invalid camera references"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        obj = context.object
        scene = context.scene

        removed = 0
        for collection in (obj.cvb_include_cameras, obj.cvb_exclude_cameras):
            for i in range(len(collection) - 1, -1, -1):
                cam = collection[i].camera
                if cam is None or cam.type != "CAMERA":
                    collection.remove(i)
                    removed += 1

        if removed == 0:
            self.report({"INFO"}, "No invalid bindings found")
        else:
            self.report({"INFO"}, f"Removed {removed} invalid binding(s)")

        refresh_visibility(scene)
        return {"FINISHED"}


class COLLECTION_OT_cvb_add_camera_binding(Operator):
    bl_idname = "collection.cvb_add_camera_binding"
    bl_label = "Add Camera Binding"
    bl_description = "Add camera to include/exclude list"
    bl_options = {"REGISTER", "UNDO"}

    target: EnumProperty(
        items=(
            ("INCLUDE", "Include", "Collection is visible only for included cameras"),
            ("EXCLUDE", "Exclude", "Collection is hidden for excluded cameras"),
        )
    )

    @classmethod
    def poll(cls, context):
        return context.collection is not None

    def execute(self, context):
        collection_owner = context.collection
        scene = context.scene

        camera = _get_selected_camera_or_active(collection_owner, scene)
        if camera is None:
            self.report({"ERROR"}, "Select a camera in the picker (or set an active scene camera)")
            return {"CANCELLED"}

        camera_collection = (
            collection_owner.cvb_include_cameras
            if self.target == "INCLUDE"
            else collection_owner.cvb_exclude_cameras
        )
        index_attr = "cvb_include_index" if self.target == "INCLUDE" else "cvb_exclude_index"

        for item in camera_collection:
            if item.camera == camera:
                self.report({"INFO"}, "Camera is already in this list")
                return {"CANCELLED"}

        item = camera_collection.add()
        item.camera = camera
        setattr(collection_owner, index_attr, len(camera_collection) - 1)
        collection_owner.cvb_enabled = True

        refresh_visibility(scene)
        return {"FINISHED"}


class COLLECTION_OT_cvb_use_active_scene_camera(Operator):
    bl_idname = "collection.cvb_use_active_scene_camera"
    bl_label = "Use Active Camera"
    bl_description = "Set the collection camera picker to the active scene camera"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.collection is not None

    def execute(self, context):
        collection_owner = context.collection
        scene = context.scene
        camera = scene.camera

        if camera is None or camera.type != "CAMERA":
            self.report({"ERROR"}, "Scene has no active camera")
            return {"CANCELLED"}

        try:
            collection_owner.cvb_camera_picker = camera
        except RuntimeError:
            self.report({"ERROR"}, "Cannot edit camera picker on this collection")
            return {"CANCELLED"}

        refresh_visibility(scene)
        return {"FINISHED"}


class COLLECTION_OT_cvb_bind_only_selected_camera(Operator):
    bl_idname = "collection.cvb_bind_only_selected_camera"
    bl_label = "Bind Only Selected Camera"
    bl_description = "Make this collection visible only for the selected camera"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.collection is not None

    def execute(self, context):
        collection_owner = context.collection
        scene = context.scene
        camera = _get_selected_camera_or_active(collection_owner, scene)

        if camera is None:
            self.report({"ERROR"}, "Select a camera in the picker (or set an active scene camera)")
            return {"CANCELLED"}

        try:
            collection_owner.cvb_enabled = True
            collection_owner.cvb_camera_picker = camera
            _clear_collection(collection_owner.cvb_include_cameras)
            _clear_collection(collection_owner.cvb_exclude_cameras)
            item = collection_owner.cvb_include_cameras.add()
            item.camera = camera
            collection_owner.cvb_include_index = 0
            collection_owner.cvb_exclude_index = 0
        except RuntimeError:
            self.report({"ERROR"}, "Cannot edit bindings on this collection")
            return {"CANCELLED"}

        refresh_visibility(scene)
        return {"FINISHED"}


class COLLECTION_OT_cvb_remove_camera_binding(Operator):
    bl_idname = "collection.cvb_remove_camera_binding"
    bl_label = "Remove Camera Binding"
    bl_description = "Remove selected camera from include/exclude list"
    bl_options = {"REGISTER", "UNDO"}

    target: EnumProperty(items=(("INCLUDE", "Include", ""), ("EXCLUDE", "Exclude", "")))

    @classmethod
    def poll(cls, context):
        return context.collection is not None

    def execute(self, context):
        collection_owner = context.collection
        scene = context.scene

        camera_collection = (
            collection_owner.cvb_include_cameras
            if self.target == "INCLUDE"
            else collection_owner.cvb_exclude_cameras
        )
        index_attr = "cvb_include_index" if self.target == "INCLUDE" else "cvb_exclude_index"

        index = getattr(collection_owner, index_attr)
        if index < 0 or index >= len(camera_collection):
            self.report({"ERROR"}, "No binding selected")
            return {"CANCELLED"}

        camera_collection.remove(index)
        if len(camera_collection) == 0:
            setattr(collection_owner, index_attr, 0)
        else:
            setattr(collection_owner, index_attr, min(index, len(camera_collection) - 1))

        refresh_visibility(scene)
        return {"FINISHED"}


class COLLECTION_OT_cvb_cleanup_bindings(Operator):
    bl_idname = "collection.cvb_cleanup_camera_bindings"
    bl_label = "Cleanup Bindings"
    bl_description = "Remove invalid camera references"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.collection is not None

    def execute(self, context):
        collection_owner = context.collection
        scene = context.scene

        removed = 0
        for camera_collection in (
            collection_owner.cvb_include_cameras,
            collection_owner.cvb_exclude_cameras,
        ):
            for i in range(len(camera_collection) - 1, -1, -1):
                cam = camera_collection[i].camera
                if cam is None or cam.type != "CAMERA":
                    camera_collection.remove(i)
                    removed += 1

        if removed == 0:
            self.report({"INFO"}, "No invalid bindings found")
        else:
            self.report({"INFO"}, f"Removed {removed} invalid binding(s)")

        refresh_visibility(scene)
        return {"FINISHED"}


class SCENE_OT_cvb_refresh_visibility(Operator):
    bl_idname = "scene.cvb_refresh_visibility"
    bl_label = "Refresh Visibility"
    bl_description = "Re-evaluate object and collection visibility for the active camera"

    def execute(self, context):
        refresh_visibility(context.scene)
        return {"FINISHED"}


class OBJECT_PT_cvb_panel(Panel):
    bl_label = "Camera Visibility"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "object"

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        obj = context.object

        col = layout.column(align=True)
        col.prop(scene, "cvb_sync_enabled", text="Enable Camera Visibility Control")
        col.operator("scene.cvb_refresh_visibility", icon="FILE_REFRESH")

        layout.separator()

        if obj.is_property_readonly("cvb_enabled"):
            layout.label(text="This object is read-only in this file.", icon="ERROR")
            layout.label(text="Create/enable a Library Override for this object.")
            return

        layout.prop(obj, "cvb_enabled", text="Control This Object")
        if not obj.cvb_enabled:
            return

        layout.prop(obj, "cvb_camera_picker", text="Camera")
        row = layout.row(align=True)
        row.operator("object.cvb_use_active_scene_camera", icon="OUTLINER_OB_CAMERA")
        row.operator("object.cvb_bind_only_selected_camera", icon="RESTRICT_VIEW_OFF")
        only_cam = _get_single_include_camera(obj)
        if only_cam is not None:
            layout.label(text=f"Only visible for: {only_cam.name} **", icon="CHECKMARK")

        row = layout.row(align=True)
        add_include = row.operator("object.cvb_add_camera_binding", text="Add Include", icon="ADD")
        add_include.target = "INCLUDE"
        add_exclude = row.operator("object.cvb_add_camera_binding", text="Add Exclude", icon="ADD")
        add_exclude.target = "EXCLUDE"

        layout.separator()
        layout.label(text="Include Cameras")
        row = layout.row()
        row.template_list(
            "CVB_UL_camera_binding_list",
            "include",
            obj,
            "cvb_include_cameras",
            obj,
            "cvb_include_index",
            rows=3,
        )
        col = row.column(align=True)
        remove_include = col.operator("object.cvb_remove_camera_binding", text="", icon="REMOVE")
        remove_include.target = "INCLUDE"

        layout.label(text="Exclude Cameras")
        row = layout.row()
        row.template_list(
            "CVB_UL_camera_binding_list",
            "exclude",
            obj,
            "cvb_exclude_cameras",
            obj,
            "cvb_exclude_index",
            rows=3,
        )
        col = row.column(align=True)
        remove_exclude = col.operator("object.cvb_remove_camera_binding", text="", icon="REMOVE")
        remove_exclude.target = "EXCLUDE"

        layout.operator("object.cvb_cleanup_camera_bindings", icon="TRASH")

        layout.separator()
        layout.label(text="Rule precedence: Exclude > Include")


class COLLECTION_PT_cvb_panel(Panel):
    bl_label = "Camera Visibility"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "collection"

    @classmethod
    def poll(cls, context):
        return context.collection is not None

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        collection_owner = context.collection

        col = layout.column(align=True)
        col.prop(scene, "cvb_sync_enabled", text="Enable Camera Visibility Control")
        col.operator("scene.cvb_refresh_visibility", icon="FILE_REFRESH")

        layout.separator()

        if collection_owner.is_property_readonly("cvb_enabled"):
            layout.label(text="This collection is read-only in this file.", icon="ERROR")
            layout.label(text="Create/enable a Library Override for this collection.")
            return

        layout.prop(collection_owner, "cvb_enabled", text="Control This Collection")
        if not collection_owner.cvb_enabled:
            return

        layout.prop(collection_owner, "cvb_camera_picker", text="Camera")
        row = layout.row(align=True)
        row.operator("collection.cvb_use_active_scene_camera", icon="OUTLINER_OB_CAMERA")
        row.operator("collection.cvb_bind_only_selected_camera", icon="RESTRICT_VIEW_OFF")
        only_cam = _get_single_include_camera(collection_owner)
        if only_cam is not None:
            layout.label(text=f"Only visible for: {only_cam.name} **", icon="CHECKMARK")

        row = layout.row(align=True)
        add_include = row.operator("collection.cvb_add_camera_binding", text="Add Include", icon="ADD")
        add_include.target = "INCLUDE"
        add_exclude = row.operator("collection.cvb_add_camera_binding", text="Add Exclude", icon="ADD")
        add_exclude.target = "EXCLUDE"

        layout.separator()
        layout.label(text="Include Cameras")
        row = layout.row()
        row.template_list(
            "CVB_UL_camera_binding_list",
            "include_collection",
            collection_owner,
            "cvb_include_cameras",
            collection_owner,
            "cvb_include_index",
            rows=3,
        )
        col = row.column(align=True)
        remove_include = col.operator("collection.cvb_remove_camera_binding", text="", icon="REMOVE")
        remove_include.target = "INCLUDE"

        layout.label(text="Exclude Cameras")
        row = layout.row()
        row.template_list(
            "CVB_UL_camera_binding_list",
            "exclude_collection",
            collection_owner,
            "cvb_exclude_cameras",
            collection_owner,
            "cvb_exclude_index",
            rows=3,
        )
        col = row.column(align=True)
        remove_exclude = col.operator("collection.cvb_remove_camera_binding", text="", icon="REMOVE")
        remove_exclude.target = "EXCLUDE"

        layout.operator("collection.cvb_cleanup_camera_bindings", icon="TRASH")

        layout.separator()
        layout.label(text="Rule precedence: Exclude > Include")


CLASSES = (
    CVB_CameraBindingItem,
    CVB_UL_camera_binding_list,
    OBJECT_OT_cvb_add_camera_binding,
    OBJECT_OT_cvb_use_active_scene_camera,
    OBJECT_OT_cvb_bind_only_selected_camera,
    OBJECT_OT_cvb_remove_camera_binding,
    OBJECT_OT_cvb_cleanup_bindings,
    COLLECTION_OT_cvb_add_camera_binding,
    COLLECTION_OT_cvb_use_active_scene_camera,
    COLLECTION_OT_cvb_bind_only_selected_camera,
    COLLECTION_OT_cvb_remove_camera_binding,
    COLLECTION_OT_cvb_cleanup_bindings,
    SCENE_OT_cvb_refresh_visibility,
    OBJECT_PT_cvb_panel,
    COLLECTION_PT_cvb_panel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)

    bpy.types.Scene.cvb_sync_enabled = BoolProperty(
        name="Enable Camera Visibility Control",
        default=True,
        update=_on_rule_change,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )

    bpy.types.Object.cvb_enabled = BoolProperty(
        name="Control This Object",
        default=False,
        update=_on_rule_change,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Object.cvb_camera_picker = PointerProperty(
        name="Camera",
        type=bpy.types.Object,
        poll=_is_camera_object,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Object.cvb_include_cameras = CollectionProperty(
        type=CVB_CameraBindingItem,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Object.cvb_exclude_cameras = CollectionProperty(
        type=CVB_CameraBindingItem,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Object.cvb_include_index = IntProperty(
        default=0,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Object.cvb_exclude_index = IntProperty(
        default=0,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )

    bpy.types.Collection.cvb_enabled = BoolProperty(
        name="Control This Collection",
        default=False,
        update=_on_rule_change,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Collection.cvb_camera_picker = PointerProperty(
        name="Camera",
        type=bpy.types.Object,
        poll=_is_camera_object,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Collection.cvb_include_cameras = CollectionProperty(
        type=CVB_CameraBindingItem,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Collection.cvb_exclude_cameras = CollectionProperty(
        type=CVB_CameraBindingItem,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Collection.cvb_include_index = IntProperty(
        default=0,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )
    bpy.types.Collection.cvb_exclude_index = IntProperty(
        default=0,
        options={"LIBRARY_EDITABLE"},
        override={"LIBRARY_OVERRIDABLE"},
    )

    _register_handler(bpy.app.handlers.depsgraph_update_post, _depsgraph_update_post)
    _register_handler(bpy.app.handlers.frame_change_post, _frame_change_post)
    _register_handler(bpy.app.handlers.render_pre, _render_pre)
    _register_handler(bpy.app.handlers.load_post, _load_post)



def unregister():
    _unregister_handler(bpy.app.handlers.depsgraph_update_post, _depsgraph_update_post)
    _unregister_handler(bpy.app.handlers.frame_change_post, _frame_change_post)
    _unregister_handler(bpy.app.handlers.render_pre, _render_pre)
    _unregister_handler(bpy.app.handlers.load_post, _load_post)

    del bpy.types.Collection.cvb_exclude_index
    del bpy.types.Collection.cvb_include_index
    del bpy.types.Collection.cvb_exclude_cameras
    del bpy.types.Collection.cvb_include_cameras
    del bpy.types.Collection.cvb_camera_picker
    del bpy.types.Collection.cvb_enabled
    del bpy.types.Object.cvb_exclude_index
    del bpy.types.Object.cvb_include_index
    del bpy.types.Object.cvb_exclude_cameras
    del bpy.types.Object.cvb_include_cameras
    del bpy.types.Object.cvb_camera_picker
    del bpy.types.Object.cvb_enabled
    del bpy.types.Scene.cvb_sync_enabled

    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
