obs = obslua
bit = require("bit")

source_def = {}
source_def.id = "lua_clock_source"
source_def.output_flags = bit.bor(obs.OBS_SOURCE_VIDEO, obs.OBS_SOURCE_CUSTOM_DRAW)

PartSeconds = 0

function timer_callback()
    PartSeconds = PartSeconds + 1
end

function image_source_load(image, file)
	obs.obs_enter_graphics();
	obs.gs_image_file_free(image);
	obs.obs_leave_graphics();

	obs.gs_image_file_init(image, file);

	obs.obs_enter_graphics();
	obs.gs_image_file_init_texture(image);
	obs.obs_leave_graphics();

	if not image.loaded then
		print("failed to load texture " .. file);
	end
end

source_def.get_name = function()
	return "Lua Clock"
end

source_def.update = function (data, settings)
	image_source_load(data.image, script_path() .. "clock-source/dial" .. obs.obs_data_get_string(settings, "Face") .. ".png")
	image_source_load(data.hour_image, script_path() .. "clock-source/hour" .. obs.obs_data_get_string(settings, "Hands") .. ".png")
	image_source_load(data.minute_image, script_path() .. "clock-source/minute" .. obs.obs_data_get_string(settings, "Hands") .. ".png")
	image_source_load(data.second_image, script_path() .. "clock-source/second" .. obs.obs_data_get_string(settings, "Hands") .. ".png")
	data.fast = obs.obs_data_get_bool(settings, "qrttics")
	return true
end

	
source_def.get_properties = function (data)
	local props = obs.obs_properties_create()
	local prop_face = obs.obs_properties_add_list(props, "Face", "Face Style", obs.OBS_COMBO_TYPE_LIST, obs.OBS_COMBO_FORMAT_STRING)
	obs.obs_property_list_add_string(prop_face,"Orignal", "")
	obs.obs_property_list_add_string(prop_face,"School", "1")
	obs.obs_property_list_add_string(prop_face,"MinTics", "2")
	obs.obs_property_list_add_string(prop_face,"NoTics", "3")
	obs.obs_property_list_add_string(prop_face,"Script", "4")
	obs.obs_property_list_add_string(prop_face,"Mine", "5")
	local prop_hands = obs.obs_properties_add_list(props, "Hands", "Hand Style", obs.OBS_COMBO_TYPE_LIST, obs.OBS_COMBO_FORMAT_STRING)
	obs.obs_property_list_add_string(prop_hands,"Orignal", "")
	obs.obs_property_list_add_string(prop_hands,"Tapered", "1")
	obs.obs_property_list_add_string(prop_hands,"Fancy", "2")
	obs.obs_property_list_add_string(prop_hands,"Mine", "3")
	obs.obs_properties_add_bool(props,"qrttics","Increment Second Hand by 1/4 second")
	return props
end

source_def.get_defaults = function(settings) 
   obs.obs_data_set_default_string(settings, "Face", "")
   obs.obs_data_set_default_string(settings, "Hands", "")
   obs.obs_data_set_default_bool(settings, "qrttics", false)
end


source_def.create = function(settings, source)
	local data = {}
	data.image= obs.gs_image_file()
	data.hour_image = obs.gs_image_file()
	data.minute_image = obs.gs_image_file()
	data.second_image = obs.gs_image_file()

	image_source_load(data.image, script_path() .. "clock-source/dial" .. obs.obs_data_get_string(settings, "Face") .. ".png")
	image_source_load(data.hour_image, script_path() .. "clock-source/hour" .. obs.obs_data_get_string(settings, "Hands") .. ".png")
	image_source_load(data.minute_image, script_path() .. "clock-source/minute" .. obs.obs_data_get_string(settings, "Hands") .. ".png")
	image_source_load(data.second_image, script_path() .. "clock-source/second" .. obs.obs_data_get_string(settings, "Hands") .. ".png")
	data.fast = obs.obs_data_get_bool(settings, "qrttics")
	local time = os.date("*t")	
	return data
end

source_def.destroy = function(data)
	obs.obs_enter_graphics();
	obs.gs_image_file_free(data.image);
	obs.gs_image_file_free(data.hour_image);
	obs.gs_image_file_free(data.minute_image);
	obs.gs_image_file_free(data.second_image);
	obs.obs_leave_graphics();
end

source_def.video_render = function(data, effect)
	if not data.image.texture then
		return;
	end

	local time = os.date("*t")
	local secs = time.sec * 4

	if (time.min == 0) then
	   PartSeconds = 0
	end
	
	if data.fast then
	   secs = PartSeconds
	end
	
	local mins = time.min + time.sec / 60.0;
	local hours = time.hour + (mins * 60.0) / 3600.0;

	effect = obs.obs_get_base_effect(obs.OBS_EFFECT_DEFAULT)

	obs.gs_blend_state_push()
	obs.gs_reset_blend_state()

	while obs.gs_effect_loop(effect, "Draw") do
		obs.obs_source_draw(data.image.texture, 0, 0, data.image.cx, data.image.cy, false);
	end

	obs.gs_matrix_push()
	obs.gs_matrix_translate3f(250, 250, 0)
	obs.gs_matrix_rotaa4f(0.0, 0.0, 1.0, 2 * math.pi / 60 * mins);
	obs.gs_matrix_translate3f(-250, -250, 0)

	while obs.gs_effect_loop(effect, "Draw") do
		obs.obs_source_draw(data.minute_image.texture, 0, 0, data.image.cx, data.image.cy, false);
	end

	obs.gs_matrix_pop()

	obs.gs_matrix_push()
	obs.gs_matrix_translate3f(250, 250, 0)
	obs.gs_matrix_rotaa4f(0.0, 0.0, 1.0, 2.0 * math.pi / 12 * hours);
	obs.gs_matrix_translate3f(-250, -250, 0)

	while obs.gs_effect_loop(effect, "Draw") do
		obs.obs_source_draw(data.hour_image.texture, 0, 0, data.image.cx, data.image.cy, false);
	end

	obs.gs_matrix_pop()

	obs.gs_matrix_push()
	obs.gs_matrix_translate3f(250, 250, 0)
	obs.gs_matrix_rotaa4f(0.0, 0.0, 1.0, 2 * math.pi / 240 * secs);
	obs.gs_matrix_translate3f(-250, -250, 0)

	while obs.gs_effect_loop(effect, "Draw") do
		obs.obs_source_draw(data.second_image.texture, 0, 0, data.image.cx, data.image.cy, false);
	end

	obs.gs_matrix_pop()

	obs.gs_blend_state_pop()
end

source_def.get_width = function(data)
	return 500
end

source_def.get_height = function(data)
	return 500
end

function script_description()
	return "Adds a \"Lua Clock\" source which draws an animated analog clock."
end
	    obs.timer_add(timer_callback, 250)

obs.obs_register_source(source_def)
