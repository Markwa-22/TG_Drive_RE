async function main(){
	await ask_theme();

	global_lang = await eel.get_global_lang()();
	if (!global_lang){
		/* Определить язык системы */
		var language = window.navigator ? (window.navigator.language ||
	                  window.navigator.systemLanguage ||
	                  window.navigator.userLanguage) : "ru";
		language = language.substr(0, 2).toUpperCase();
		if (language == "RU"){
			global_lang = language
		}
		else{
			global_lang = "EN"
		}
		eel.change_lang(global_lang);
	}

	setTimeout(function(){document.body.style.transition = "0.5s";},1000)
	notifications_element = document.getElementById('notifications')
	await eel.starting()();
	document.getElementById('path_str').innerHTML = await eel.get_saved_path()();
	setup_arrow();
	await gotopath(document.getElementById('path_str').innerHTML, auto=true);

	show_preview = await eel.show_preview_setting()();
	if (show_preview){
		document.getElementById('files_preview').checked = true;
	}

	load_lang();
	document.getElementById('lang_select').value = global_lang;

	update_lightball()

	try{init_sidebar_resizer();}catch(e){}

	// Load temp folder setting
	await load_temp_folder();

	// Настройка сжатия папок
	try{await load_folder_compression();}catch(e){}

	// Очередь: значок в шапке, настройка уведомлений
	try{await queue_init();}catch(e){}
}

async function memory_used(){
	memoryused = await eel.memory_used()();
	document.getElementById('memory_used_int').innerHTML = memoryused
}

async function ask_theme(){
	theme_unswer = await eel.check_theme()();
	if (theme_unswer){
		if (theme_unswer == "dark"){
			document.getElementById("theme-link").setAttribute("href", "styles/dark.css");
			theme = "dark";
		}
		else{
			document.getElementById("theme-link").setAttribute("href", "styles/light.css");
			theme = "light";
		}
	}
	else{
		/*Определить тему системы*/
		const darkThemeMq = window.matchMedia("(prefers-color-scheme: dark)");
		if (darkThemeMq.matches) {
    		document.getElementById("theme-link").setAttribute("href", "styles/dark.css");
			theme = "dark";
			eel.save_theme(theme);
		}
		else{
    		document.getElementById("theme-link").setAttribute("href", "styles/light.css");
			theme = "light";
			eel.save_theme(theme);			
		}
	}
}
function update_lightball(){
	if (theme == "dark"){
		document.getElementById("dark_mode").title = LANGUAGES[global_lang].main.dark_theme_on
		document.getElementById("dark_mode_img").src = "images/light.png";
	}
	else{
		document.getElementById("dark_mode").title = LANGUAGES[global_lang].main.dark_theme_off
		document.getElementById("dark_mode_img").src = "images/dark_light.png";
	}
}

theme = "light";
async function change_theme(){
	let lightTheme = "styles/light.css";
	let darkTheme = "styles/dark.css";

	var link = document.getElementById("theme-link");
	var currTheme = link.getAttribute("href");

    if(currTheme == lightTheme)
    {
   		currTheme = darkTheme;
   		theme = "dark";
   		document.getElementById("dark_mode").title = LANGUAGES[global_lang].main.dark_theme_on;
		document.getElementById("dark_mode_img").src = "images/light.png";
    }
    else
    {    
		currTheme = lightTheme;
		theme = "light";
		document.getElementById("dark_mode").title = LANGUAGES[global_lang].main.dark_theme_off
		document.getElementById("dark_mode_img").src = "images/dark_light.png";
    }
    link.setAttribute("href", currTheme);
    await eel.save_theme(theme);
}

async function setup_arrow(){
	curent_arrow = await eel.get_curent_arrow()();
	if (curent_arrow == "by_alphabet"){
		document.getElementById("by_alphabet_arrow").innerHTML = "&darr;";
		document.getElementById("by_date_arrow").innerHTML = "";
	}
	if (curent_arrow == "by_alphabet_reverse"){
		document.getElementById("by_alphabet_arrow").innerHTML = "&uarr;";
		document.getElementById("by_date_arrow").innerHTML = "";
	}
	if (curent_arrow == "by_date"){
		document.getElementById("by_alphabet_arrow").innerHTML = "";
		document.getElementById("by_date_arrow").innerHTML = "&darr;";
	}
	if (curent_arrow == "by_date_reverse"){
		document.getElementById("by_alphabet_arrow").innerHTML = "";
		document.getElementById("by_date_arrow").innerHTML = "&uarr;";
	}
}

function build_progress(elem, id){
	let p = document.createElement('p');
	$(p).attr("class", "progress_text");
	p.innerHTML = elem;

	let bar = document.createElement('progress');
	$(bar).attr("id", "progress_" + id);
	$(bar).attr("max", 100);
	$(bar).attr("value", 0);

	let a = document.createElement('a');
	$(a).attr("id", "a_" + id);

	p.appendChild(bar);
	p.appendChild(a);
	progress_area.appendChild(p);
}

var stop_transmission = false;
var srcEvent = false;
async function get_src(){
	if (!srcEvent){
		srcEvent = true;
		var array = await eel.get_path()();
		if (array.length == 0 || array == "" || array == null){
			;
		}
		else{
			global_array = array;
			progress_area = document.getElementById('progress_area');
			progress_area.innerHTML = "";

			names = new Array();
			var i = 1;
			array.forEach(function(file){
				splited = file.split('/');
				name = splited[splited.length-1];
				if (names.length == 0){
					names.push("'" + name + "'");
				}
				else{
					names.push(" '" + name + "'");
				}
				build_progress(name, i)
				i+=1;
			}
			)
			if (array.length == 1){
				document.getElementById("path_text").value = array[0];
			}
			else{
				document.getElementById("path_text").value = names;
			}
			upload();
		}
		setTimeout(function() {srcEvent = false;}, 10);
	}
}

var folderEvent = false;
async function get_folder_src(){
	if (!folderEvent){
		folderEvent = true;
		var folder = await eel.get_folder()();
		if (folder == "" || folder == null){
			;
		}
		else{
			global_array = [folder];
			progress_area = document.getElementById('progress_area');
			progress_area.innerHTML = "";

			splited = folder.split('/');
			name = splited[splited.length-1];
			
			build_progress(name, 1);
			document.getElementById("path_text").value = folder;
			upload();
		}
		setTimeout(function() {folderEvent = false;}, 10);
	}
}

var multipleEvent = false;
async function get_multiple_src(){
	if (!multipleEvent){
		multipleEvent = true;
		var items = await eel.get_multiple_items()();
		if (items == null || items.length == 0){
			;
		}
		else{
			global_array = items;
			progress_area = document.getElementById('progress_area');
			progress_area.innerHTML = "";

			names = new Array();
			var i = 1;
			items.forEach(function(item){
				splited = item.split('/');
				name = splited[splited.length-1];
				if (names.length == 0){
					names.push("'" + name + "'");
				}
				else{
					names.push(" '" + name + "'");
				}
				build_progress(name, i);
				i+=1;
			});
			
			if (items.length == 1){
				document.getElementById("path_text").value = items[0];
			}
			else{
				document.getElementById("path_text").value = names;
			}
			upload();
		}
		setTimeout(function() {multipleEvent = false;}, 10);
	}
}

function clip_path(){
	// Порог обрезки крошек зависит от ширины строки (раньше было жёстко 320px)
	const path_head = document.getElementById('head');
	const max_path_width = Math.max(320, (path_head ? path_head.clientWidth : 320) - 150);
	x = 2
	while (document.getElementById('Path').offsetWidth > max_path_width){
		path_area = document.getElementById('Path');
		path_area.innerHTML = "";

		a1 = document.createElement('a');
		a1.innerHTML = "...";
		$(a1).attr("class", "path_link");
		$(a1).attr("onclick", "gotopath('/');");
		path_area.appendChild(a1);

		a2 = document.createElement('a');
		a2.innerHTML = "/";
		path_area.appendChild(a2);

		arr = document.getElementById('path_str').innerHTML.split('/');
		for (let i = x; i < arr.length; i++){
			if (arr[i] != ""){
				main_a = document.createElement('a');

				main_a.innerHTML = arr[i];
				$(main_a).attr("class", "path_link");
				str = "/";
				for (let y = 1; y < i; y++){
					str += arr[y] + "/";
				}
				$(main_a).attr("onclick", "gotopath('"+str+arr[i]+"/');");

				path_area.appendChild(main_a);

				a = document.createElement('a');
				a.innerHTML = "/";
				path_area.appendChild(a);
			}
		}
		x += 1;
	}
}

async function build_browser(array){
	let browser = document.getElementById('FileBrowser')
	browser.innerHTML = "";

	// Кнопка Назад
	let back = document.createElement('div');
	$(back).attr("id", "back");
	$(back).attr("class", "element");
	$(back).attr("title", LANGUAGES[global_lang].main.back);
	$(back).attr("onclick", "change_dir('back')");

	let back_img = document.createElement('img');
	$(back_img).attr("src", "images/more.png");
	back.appendChild(back_img);
	browser.appendChild(back);

	// Кнопка сортировки
	let sort = document.createElement('div');
	$(sort).attr("id", "sorting");
	$(sort).attr("title", LANGUAGES[global_lang].main.sort2);
	$(sort).attr("onclick", "show_sort_menu(event)");

	let sort_img = document.createElement('img');
	$(sort_img).attr("src", "images/sorting.png");
	sort.appendChild(sort_img);
	browser.appendChild(sort);

	// hr
	hr = document.createElement('hr');
	$(hr).attr("align", "center");
	browser.appendChild(hr);

	if (array['folders'].length == 0 && array['files'].length == 0){
		div = document.createElement('div');
		$(div).attr("id", "empty_brows");
		$(div).attr("align", "center");
		div.innerHTML = LANGUAGES[global_lang].main.search_empty
		browser.appendChild(div);
	}

	// Папки
	for (let i = 0; i < array['folders'].length; i++){
		main_div = document.createElement('div');
		$(main_div).attr("class", "folder element");
		$(main_div).attr("id", "folder:" + array['folders'][i]);
		$(main_div).attr("onclick", "select('folder','"+array['folders'][i]+"')");
		$(main_div).attr("ondblclick", "change_dir('open','"+array['folders'][i]+"')");

		img = document.createElement('img');
		$(img).attr("src", "images/folder.png");

		div_text = document.createElement('div');
		div_text.innerHTML = array['folders'][i];
		$(div_text).attr("class", "element_name");
		$(div_text).attr("title", array['folders'][i]);
		
		main_div.appendChild(img);
		main_div.appendChild(div_text);

		// Функции
		div = document.createElement('div');
		$(div).attr("class", "functions");
		
		img1 = document.createElement('img');
		$(img1).attr("src", "images/draw.png");
		$(img1).attr("title", LANGUAGES[global_lang].main.rename);
		$(img1).attr("onclick", "rename('folder','"+array['folders'][i]+"');");

		img2 = document.createElement('img');
		$(img2).attr("src", "images/trash.png");
		$(img2).attr("title", LANGUAGES[global_lang].main.delete);
		$(img2).attr("onclick", "delete_('folder','"+array['folders'][i]+"');");

		div.appendChild(img1);
		div.appendChild(img2);


		main_div.appendChild(div);
		browser.appendChild(main_div);
	}

	if (array['folders'].length != 0){
		// hr
		hr = document.createElement('hr');
		$(hr).attr("align", "center");
		browser.appendChild(hr);
	}

	// Файлы
	for (let i = 0; i < array['files'].length; i++){
		if (array['files'][i] != ""){
			main_div = document.createElement('div');
			$(main_div).attr("class", "file element");
			$(main_div).attr("onclick", "select('file','"+array['files'][i]+"')");
			$(main_div).attr("ondblclick", "show_details('"+array['files'][i]+"')");
			$(main_div).attr("id", "file:" + array['files'][i]);

			img = document.createElement('img');
			$(img).attr("src", await eel.file_type(array['files'][i])());

			div_text = document.createElement('div');
			div_text.innerHTML = array['files'][i];
			$(div_text).attr("class", "element_name");
			$(div_text).attr("title", array['files'][i]);
			
			main_div.appendChild(img);
			main_div.appendChild(div_text);
			add_entry_badges(main_div, array['files'][i]);

			// Функции
			div = document.createElement('div');
			$(div).attr("class", "functions");
			
			img1 = document.createElement('img');
			$(img1).attr("src", "images/draw.png");
			$(img1).attr("title", LANGUAGES[global_lang].main.rename);
			$(img1).attr("onclick", "rename('file','"+array['files'][i]+"');");

			img2 = document.createElement('img');
			$(img2).attr("src", "images/trash.png");
			$(img2).attr("title", LANGUAGES[global_lang].main.delete);
			$(img2).attr("onclick", "delete_('file','"+array['files'][i]+"');");

			div.appendChild(img1);
			div.appendChild(img2);


			main_div.appendChild(div);
			browser.appendChild(main_div);
		}
	}
}

async function build_path(){
	path = document.getElementById('path_str').innerHTML;
	clip_path();
	array = await eel.build_path(path)();
	ierarhy_array = array;
	await build_sidebar();
	if (array != null){
		await build_browser(array);
	}
	else{
		let browser = document.getElementById('FileBrowser')
		browser.innerHTML = "";
		div = document.createElement('div');
		$(div).attr("id", "empty_brows");
		$(div).attr("align", "center");
		div.innerHTML = LANGUAGES[global_lang].main.search_empty
		browser.appendChild(div);
	}
}


eel.expose(progres);
function progres(x, y, percents) {
	const el = document.getElementById('progress_' + x);
	if (el) {el.value = percents;}
	const label = document.getElementById('a_' + x);
	if (label) {label.innerHTML = percents + "%";}
	return !!stop_transmission;
}

// События очереди из Python (старт/прогресс/финиш задания)
eel.expose(queue_event);
function queue_event(payload) {
	try { window.dispatchEvent(new CustomEvent('tg-queue-event', {detail: payload})); } catch (e) {}
	return true;
}

async function upload(){
	path = document.getElementById('path_str').innerHTML;
	if (global_array.length != 0){
		stop_transmission = false;
		document.getElementById("upload_button").innerHTML = LANGUAGES[global_lang].main.cancel_upload
		document.getElementById("upload_button").onclick = function(){stop_transmission = true; try{eel.cancel_upload()();}catch(e){}}
		
		// ✅ НОВОЕ: Показать индикатор параллельной загрузки
		if (global_array.length > 1) {
			console.log(`🚀 Параллельная загрузка ${global_array.length} файлов...`);
		}
		
		unswer = await eel.upload(global_array, path)();
		for (i=0;i<unswer.length;i++){await Warning(unswer[i])}
		array = await eel.read_path()();
		build_path();
		memory_used();
		setTimeout(function() {
			document.getElementById('progress_area').innerHTML = "";
			document.getElementById("path_text").value = ""
			document.getElementById("upload_button").innerHTML = LANGUAGES[global_lang].main.upload
			document.getElementById("upload_button").onclick = function(){get_src()}
		}, 300);
	}
}

async function rebuild(old, what){
	label = document.getElementById(what+":"+old);
	label.innerHTML = "";

	img = document.createElement('img');
	if (what == "file"){
		$(img).attr("src", await eel.file_type(old)());
	}
	else{
		$(img).attr("src", "images/folder.png");		
	}

	div_text = document.createElement('div');
	div_text.innerHTML = old;
	$(div_text).attr("class", "element_name");
	$(div_text).attr("title", old);
			
	label.appendChild(img);
	label.appendChild(div_text);
	add_entry_badges(label, old);

	// Функции
	div = document.createElement('div');
	$(div).attr("class", "functions");
	
	img1 = document.createElement('img');
	$(img1).attr("src", "images/draw.png");
	$(img1).attr("title", LANGUAGES[global_lang].main.rename);
	$(img1).attr("onclick", "rename('"+what+"','"+old+"');");

	img2 = document.createElement('img');
	$(img2).attr("src", "images/trash.png");
	$(img2).attr("title", LANGUAGES[global_lang].main.delete);
	$(img2).attr("onclick", "delete_('"+what+"','"+old+"');");

	div.appendChild(img1);
	div.appendChild(img2);

	label.appendChild(div);
}

async function rename_file(old, False=false){
	if (False){
		rebuild(old, 'file');
	}
	else if (old == document.getElementById('rename_').value){
		rebuild(old, 'file');
	}
	else{
		if (!full_path){
			new_name = document.getElementById('path_str').innerHTML + document.getElementById('rename_').value;
		}
		else{
			new_name = document.getElementById('rename_').value;
		}
		arr = new_name.split("/");
		path = "/";
		for (let i = 1; i < arr.length-1; i++){
			path += arr[i] + "/";
		}
		name = arr[arr.length-1]

		tmp_ar = await eel.build_path(path)();
		
		for (let i = 0; i < tmp_ar['files'].length; i++){
			if (tmp_ar['files'][i] == name){
				await Warning(LANGUAGES[global_lang].main.file_already_exist)
				return;
			}
		}

		await eel.rename_file(document.getElementById('path_str').innerHTML + old, new_name)();
		build_path();
		
	}
	full_path = false;
	setTimeout(function() {renaming_event = false;}, 100);
}
async function rename_folder(old, False=false){
	renaming_event = false;
	if (False){
		rebuild(old, 'folder');
	}
	else if (old == document.getElementById('rename_').value){
		rebuild(old, 'folder');
	}
	else{
		new_name = document.getElementById('rename_').value;
		str = "";
		arr = document.getElementById('path_str').innerHTML.split('/');
		for (let i = 1; i < arr.length; i++){
			str += "/" + arr[i];
		}
		tmp_ar = await eel.build_path(str)();
		
		for (let i = 0; i < tmp_ar['folders'].length; i++){
			if (tmp_ar['folders'][i] == new_name){
				await Warning(LANGUAGES[global_lang].main.folder_already_exist)
				return;
			}
		}
	
		if (!full_path){
			new_name = document.getElementById('path_str').innerHTML + document.getElementById('rename_').value + "/";	
		}
		else{
			new_name = document.getElementById('rename_').value + "/";
		}
		
		old_path = document.getElementById('path_str').innerHTML + old + "/";
		await eel.rename_folder(old_path, new_name)();
		build_path();
	}
	
	full_path = false;
	setTimeout(function() {renaming_folder = false;}, 100);

}

full_path = false;
function show_full_path(){
	if (!full_path){
		full_path = true;
		now = document.getElementById('rename_').value;
		document.getElementById('rename_').value = document.getElementById('path_str').innerHTML + now;
		document.getElementById('show_full_path').style.display = "none";
		document.getElementById('rename_').style.width = "190px";
	}
}


extra_func = false;
renaming_folder = false;
renaming_event = false;
now_renaming = "";
now_renaming_type = "";
async function rename(what, current){
	if (renaming_event){
		rebuild(now_renaming, now_renaming_type);
	}
	now_renaming = current;
	now_renaming_type = what;
	extra_func = true;
	renaming_event = true;
	renaming_folder = false;
	if (what == "folder"){renaming_folder = true;}

	label = document.getElementById(what+":" + current);
	label.innerHTML = "";

	$(label).attr("class", what+" element");
	$(label).attr("id", what+":" + current);

	img = document.createElement('img');
	if (what == "file"){
		$(img).attr("src", await eel.file_type(current)());
	}
	else{
		$(img).attr("src", "images/folder.png");		
	}
	label.appendChild(img);

	form = document.createElement('form');
	$(form).attr("onsubmit", "rename_"+what+"('"+current+"'); return false;");

	input = document.createElement('input');
	input.required = true;
	$(input).attr("id", "rename_");
	$(input).attr("value", current);
	$(input).attr("style", "width: 155px;");

	button = document.createElement('input')
	$(button).attr("type", "submit");
	$(button).attr("value", "OK");

	button2 = document.createElement('button')
	button2.innerHTML = LANGUAGES[global_lang].main.no;
	$(button2).attr("onclick", "rename_"+what+"('"+current+"', False=true)");

	form.appendChild(input);
	form.appendChild(button);
	form.appendChild(button2);

	label.appendChild(form);

	img2 = document.createElement('img');
	$(img2).attr("src", "images/full.png");
	$(img2).attr("title", LANGUAGES[global_lang].main.show_full_path);
	$(img2).attr("id", "show_full_path");
	$(img2).attr("onclick", "show_full_path();");

	label.appendChild(img2);
	setTimeout(function() {extra_func = false;}, 500);
}
deleted_event = false;
async function delete_(what, current){
	extra_func = true;
	clear_select();
	deleted_event = true;
	if (confirm(LANGUAGES[global_lang].main.delete_q + current + "?")){
		if (what == "file"){
			await eel.delete_file(document.getElementById('path_str').innerHTML + current)();
			build_path();
		}
		if (what == "folder"){
			await eel.delete_folder(document.getElementById('path_str').innerHTML + current + "/")();
			build_path();			
		}
		memory_used();
	}
	setTimeout(function() {deleted_event = false;}, 100);
	setTimeout(function() {extra_func = false;}, 500);
}

function change_dir(how, new_path=""){
	if (!renaming_event){
		if (!extra_func){
			if (!renaming_folder){
				if (how == "open"){
					path_area = document.getElementById('Path');
					main_a = document.createElement('a');

					main_a.innerHTML = new_path;
					$(main_a).attr("class", "path_link");
					$(main_a).attr("onclick", "gotopath('"+document.getElementById('path_str').innerHTML+new_path+"/');");

					path_area.appendChild(main_a);

					a = document.createElement('a');
					a.innerHTML = "/";
					path_area.appendChild(a);

					document.getElementById('path_str').innerHTML = document.getElementById('path_str').innerHTML + new_path + "/";
					build_path();
					setTimeout(function(){selected_objs = [];show_move_manu();}, 50)
				}
				if (how == "back"){
					if (document.getElementById('path_str').innerHTML != "/"){
						path_area = document.getElementById('Path');
						path_area.innerHTML = "";

						a = document.createElement('a');
						$(a).attr("style", "padding: 4px;");
						$(a).attr("class", "path_link");
						$(a).attr("onclick", "gotopath('/');");
						path_area.appendChild(a);

						a = document.createElement('a');
						a.innerHTML = "/";
						path_area.appendChild(a);

						str = "/";
						arr = document.getElementById('path_str').innerHTML.split('/');
						for (let i = 1; i < arr.length-2; i++){

							main_a = document.createElement('a');

							main_a.innerHTML = arr[i];
							$(main_a).attr("class", "path_link");
							$(main_a).attr("onclick", "gotopath('"+str+arr[i]+"/');");

							path_area.appendChild(main_a);

							a = document.createElement('a');
							a.innerHTML = "/";
							path_area.appendChild(a);


							str += arr[i] + "/";
						}
						document.getElementById('path_str').innerHTML = str;
						build_path();
					}
				}
				eel.save_current_path(document.getElementById('path_str').innerHTML)();
			
			}
		}
	}
}

show_event = false;
async function new_folder(what=""){
	if (what == "create"){
		name = document.getElementById('name').value;
		if (array != null){
			temp_arr = array['folders'];
			for(var i = 0; i < temp_arr.length; i++) {
				if (temp_arr[i] == name){
					await Warning(LANGUAGES[global_lang].main.folder_already_exist2)
					return;
				}
			}
		}
		await eel.create_folder(document.getElementById('path_str').innerHTML + name + "/")();
		show_more();
		await build_path();
		new_folder();
	}
	else{
		if (!show_event){
			document.getElementById('new_folder').style.display = "inline-block";
			setTimeout(function() {show_event = true;}, 100);
		}
		if (show_event){
			document.getElementById('name').value = "";
			document.getElementById('new_folder').style.display = "none";
			setTimeout(function() {show_event = false;}, 100);
		}
	}
}

more_showed = false;
more_showed_event = false;
async function show_more(){
	if (!more_showed_event){
		more_showed_event = true;
		more_showed = !more_showed;
		if (more_showed){
			document.getElementById('More').style.display = "inline-block";
			await new Promise(resolve => setTimeout(resolve, 100));
			document.getElementById('More').style.marginTop = "20px";
			document.getElementById('More').style.opacity = 1;
			document.getElementById('create_img').src = "images/delete.png";
			document.getElementById('Uploader').className = "disabled";
			document.getElementById('more_button').title = LANGUAGES[global_lang].main.less;
		}
		else{
			document.getElementById('More').style.opacity = 0;
			document.getElementById('More').style.marginTop = "-200px";
			document.getElementById('create_img').src = "images/add.png";	
			document.getElementById('Uploader').className = "";
			document.getElementById('name').value = "";
			document.getElementById('new_folder').style.display = "none";
			await new Promise(resolve => setTimeout(resolve, 140));
			document.getElementById('More').style.display = "none";
			document.getElementById('more_button').title = LANGUAGES[global_lang].main.more;
			show_event = false;
		}
		setTimeout(function() {more_showed_event = false;}, 100);
	}
}

function gotopath(path, auto=false){
	if (!auto){
		if (document.getElementById('path_str').innerHTML == path){
			return;
		}
		document.getElementById('path_str').innerHTML = path;
		eel.save_current_path(document.getElementById('path_str').innerHTML)();
	}
	if (auto){
		hide_search();
		document.getElementById('path_str').innerHTML = path;
		eel.save_current_path(document.getElementById('path_str').innerHTML)();
	}
	build_path();

	path_area = document.getElementById('Path');
	path_area.innerHTML = "";

	a = document.createElement('a');
	$(a).attr("style", "padding: 4px;");
	$(a).attr("class", "path_link");
	$(a).attr("onclick", "gotopath('/');");
	path_area.appendChild(a);

	a = document.createElement('a');
	a.innerHTML = "/";
	path_area.appendChild(a);

	arr = path.split('/');
	for (let i = 1; i < arr.length-1; i++){
		main_a = document.createElement('a');

		main_a.innerHTML = arr[i];
		$(main_a).attr("class", "path_link");
		str = "/";
		for (let y = 1; y < i; y++){
			str += arr[y] + "/";
		}
		$(main_a).attr("onclick", "gotopath('"+str+arr[i]+"/');");

		path_area.appendChild(main_a);

		a = document.createElement('a');
		a.innerHTML = "/";
		path_area.appendChild(a);
	}
	clip_path();
}


function escape(event){
	if (event.keyCode == 27){
		const paths_modal = document.getElementById('paths_modal');
		if (paths_modal && paths_modal.style.display == "flex"){
			hide_paths_modal();
			return;
		}
		if (detail_showed){
			hide_details();
		}
		else if (search_showed){
			hide_search();
		}
		else if (showed_sort_menu){
			hide_sort_menu();
		}
		else if (show_event){
			document.getElementById('new_folder').style.display = "none";
			show_event = false;
		}
		else if (more_showed){
			show_more();
		}
		else if (renaming_event){
			rebuild(now_renaming, now_renaming_type);
			renaming_event = false;
		}
		else{
			change_dir('back');
		}
	}
}

async function delete_empty_folders(){
	if (confirm(LANGUAGES[global_lang].main.delete_all_emptys)){
		await eel.delete_empty_folders(document.getElementById('path_str').innerHTML)();
		show_more();
		build_path();
	}
}

search_showed = false;
async function search_show(){
	if (!renaming_event){
		if (!extra_func){
			if (!search_showed){
				document.getElementById('background_disabled').style.pointerEvents =  "none";
				document.getElementById('background').style.filter = "blur(3px)";
				document.getElementById('search').style.display = "flex";
				document.getElementById('search_input').focus()
				await new Promise(resolve => setTimeout(resolve, 0));
				document.getElementById('search').style.opacity = 1;
				
				setTimeout(function() {search_showed = true;}, 300);
			}
		}
	}
}
async function hide_search(){
	if (search_showed){
		search_showed = false;
		document.getElementById('background_disabled').style.pointerEvents =  "auto";
		document.getElementById('background').style.filter = "blur(0px)";
		document.getElementById('search').style.opacity = 0;
		await new Promise(resolve => setTimeout(resolve, 300));
		document.getElementById("search_input").value = ""
		start_search()
		document.getElementById('search').style.display = "none";
	}
}
var timout_id;
function search_wait(e){
	if (timout_id) {
		clearTimeout(timout_id);
	}
	timout_id = setTimeout(function(){
		start_search();
	}, 400);
}
async function start_search(){
	text = document.getElementById("search_input").value
	if (text){
		array = await eel.search(text)();

		let browser = document.getElementById('Search_Browser')
		browser.innerHTML = "";

		if (array['folders'].length == 0 && array['files'].length == 0 ){
			p = document.createElement("p")
			p.id = "empty"
			p.innerHTML = LANGUAGES[global_lang].main.search_empty
			browser.appendChild(p);
		}

		// Папки
		for (let i = 0; i < array['folders'].length; i++){
			main_div = document.createElement('div');
			$(main_div).attr("class", "folder element");
			$(main_div).attr("onclick", "gotopath('"+array['folders'][i]+"', auto=true);");

			img = document.createElement('img');
			$(img).attr("src", "images/folder.png");

			div_text = document.createElement('div');
			div_text.innerHTML = array['folders'][i];
			$(div_text).attr("class", "element_name");
			$(div_text).attr("title", LANGUAGES[global_lang].main.go_to);
			
			main_div.appendChild(img);
			main_div.appendChild(div_text);

			browser.appendChild(main_div);
			document.getElementById("search").style.height = document.getElementById('Search_Browser').offsetHeight + 150 + "px"
		}

		if (array['folders'].length != 0 && array['files'].length != 0 ){
			// hr
			hr = document.createElement('hr');
			$(hr).attr("align", "center");
			browser.appendChild(hr);
		}

		// Файлы
		for (let i = 0; i < array['files'].length; i++){
			if (array['files'][i] != ""){
				main_div = document.createElement('div');
				$(main_div).attr("class", "file element");

				path_to_file_temp = array['files'][i].split('/'); path_to_file = "";
				for (j=0;j<path_to_file_temp.length-1; j++){path_to_file+=path_to_file_temp[j]+"/"}

				$(main_div).attr("onclick", "gotopath('"+path_to_file+"', auto=true);");
				$(main_div).attr("id", "file:" + array['files'][i]);

				img = document.createElement('img');
				$(img).attr("src", await eel.file_type(array['files'][i])());

				div_text = document.createElement('div');
				div_text.innerHTML = array['files'][i];
				$(div_text).attr("class", "element_name");
				$(div_text).attr("title", LANGUAGES[global_lang].main.go_to);
				
				main_div.appendChild(img);
				main_div.appendChild(div_text);
				add_entry_badges(main_div, array['files'][i]);

				browser.appendChild(main_div);
				document.getElementById("search").style.height = document.getElementById('Search_Browser').offsetHeight + 150 + "px"
			}
		}
	}
	else{
		browser = document.getElementById('Search_Browser')
		browser.innerHTML = "";
		p = document.createElement("p")
		p.id = "empty"
		p.innerHTML = LANGUAGES[global_lang].main.search_empty
		browser.appendChild(p);
	}
	document.getElementById("search").style.height = document.getElementById('Search_Browser').offsetHeight + 150 + "px"
}

detail_showed = false;
async function show_details(file){
	if (!renaming_event){
		if (!extra_func){
			if (!detail_showed){
				document.getElementById('img_details').src = await eel.file_type(file)();
				document.getElementById('background_disabled').style.pointerEvents =  "none";
				document.getElementById('background').style.filter = "blur(5px)";
				document.getElementById('details').style.top = 0;
				document.getElementById('details').style.opacity = 1;
				document.getElementById('file_name').innerHTML = file;
				document.getElementById('file_size').innerHTML = await eel.file_size(document.getElementById('path_str').innerHTML + file)();
				setTimeout(function() {detail_showed = true;}, 500);
				if (show_preview){
					preview = await eel.show_preview(document.getElementById('path_str').innerHTML + file)();
					if (preview){
						document.getElementById('img_details').src = preview
					}
				}
			}
		}
	}
}
function hide_details(){
	if (detail_showed){
		detail_showed = false;
		document.getElementById('background_disabled').style.pointerEvents =  "auto";
		document.getElementById('background').style.filter = "blur(0px)";
		document.getElementById('details').style.top = "-200%";
		document.getElementById('details').style.opacity = 0;

		document.getElementById('progress_area2').style.display = "none";
		eel.delete_preview();
	}
}

function show_progress_2(){
	progress_area = document.getElementById('progress_area2');
	progress_area.style.display = "block";
	document.getElementById('gotofile_button').style.display = "none";
	document.getElementById('progress_bar2').value = 0;
	document.getElementById('progress_text2').innerHTML = "0%";
}
eel.expose(change_progress);
function change_progress(value){
	const bar2 = document.getElementById('progress_bar2');
	const text2 = document.getElementById('progress_text2');
	if (bar2){bar2.value = value;}
	if (text2){text2.innerHTML = value + "%";}
	// Пакетное скачивание: тот же прогресс показываем в зоне загрузки
	if (batch_download_active){
		try{
			const bar = document.getElementById('batch_bar');
			const txt = document.getElementById('batch_text');
			if (bar){bar.value = value;}
			if (txt){txt.innerHTML = value + "% (" + batch_download_index + "/" + batch_download_total + ")";}
		}
		catch(e){}
	}
	return true;
}
async function openFile(){
	await eel.opendir(dir)();
}

async function download(){
	file = document.getElementById('path_str').innerHTML + document.getElementById('file_name').innerHTML;
	dir = await eel.download_dir(file)();
	if (dir != null){
		await show_progress_2();
		unwser = await eel.download(file, dir)();
		if (unwser){
			document.getElementById('gotofile_button').style.display = "inline-block";
		}
		if (!unwser){
			await Error(LANGUAGES[global_lang].main.download_er+document.getElementById('file_name').innerHTML, false)
		}
	}
}

showed_sort_menu = false;
async function show_sort_menu(e){
	if (!showed_sort_menu){
		const menu = document.getElementById("sort_menu");
		menu.style.display = "block";
		await new Promise(resolve => setTimeout(resolve, 0));
		/* Меню открывается в точке нажатия, но кнопка сортировки стоит у правого
		   края окна, поэтому раньше оно уходило за границу и обрезалось.
		   Теперь оно прижимается к окну, а если справа не хватает места —
		   разворачивается влево от точки нажатия. offsetWidth берём до scale(),
		   поэтому ширина корректная (трансформация на layout не влияет). */
		const margin = 8;
		const w = menu.offsetWidth;
		const h = menu.offsetHeight;
		let x = e.clientX;
		const y = e.clientY;
		const to_left = (x + w + margin > window.innerWidth);
		if (to_left){ x = x - w; }
		x = Math.max(margin, Math.min(x, window.innerWidth - w - margin));
		const top = Math.max(margin, Math.min(y, window.innerHeight - h - margin));
		menu.style.transformOrigin = to_left ? "right top" : "left top";
		menu.style.top = top + "px";
		menu.style.left = x + "px";
		menu.style.transform = "scale(1)"
		setTimeout(function() {showed_sort_menu = true;}, 50)
	}
}
function hide_sort_menu(){
	if (showed_sort_menu){
		document.getElementById("sort_menu").style.display = "none";
		document.getElementById("sort_menu").style.transform = "scale(0)"
		showed_sort_menu = false;
	}
}

async function sort_by(what){
	await eel.sort_by(what);
	setup_arrow();
	build_path();
}

selected_objs = []
selected_event = false;
function select(what, name){
	if (!detail_showed && !search_showed && !renaming_event && !renaming_folder && !deleted_event){
		selected_event = true;
		for (i=0;i<selected_objs.length;i++){
			if ([what,name].join() == selected_objs[i].join()){
				selected_objs.splice(i, 1)
				document.getElementById(what+":"+name).classList.remove("selected_"+what);
				setTimeout(function() {selected_event = false;}, 50);
				show_move_manu()
				return
			}
		}
		selected_objs.push([what,name])
		document.getElementById(what+":"+name).classList.add("selected_"+what);
		setTimeout(function() {selected_event = false;}, 50);
		show_move_manu()
	}
}
function clear_select(){
	if (!selected_event || renaming_event || renaming_folder){
		if (!move_event){
			for (i=0;i<selected_objs.length;i++){
				document.getElementById(selected_objs[i][0]+":"+selected_objs[i][1]).classList.remove("selected_"+selected_objs[i][0]);
			}
			selected_objs = []
			show_move_manu()
		}
	}
}
async function show_move_manu(){
	update_status_bar();
	if (selected_objs.length>0){
		if (!more_showed){
			document.getElementById("move_menu").style.display = "inline-block";
			await new Promise(resolve => setTimeout(resolve, 0));
			document.getElementById("move_menu").style.opacity = 1;
			document.getElementById("move_menu").style.transform = "scale(1)";
		}
	}
	else{
		document.getElementById("move_menu").style.opacity = 0;
		document.getElementById("move_menu").style.transform = "scale(0.4)";
		await new Promise(resolve => setTimeout(resolve, 100));
		document.getElementById("move_menu").style.display = "none";
		document.getElementById("new_path").style.display = 'none';
	}
}
move_event = false;
function move_menu(what=""){
	move_event = true;
	if (what){
		document.getElementById("move_path").value = document.getElementById("path_str").innerHTML
		document.getElementById("new_path").style.display = 'inline-block';
		build_move_picker();
	}
	setTimeout(function() {move_event = false;}, 100);
}
shift_pressed = false;
function shift_down(e){if(e.keyCode==16){shift_pressed = true;}}
function shift_up(e){if(e.keyCode==16){shift_pressed = false;}}
async function up_or_down_key(e){
	if (!detail_showed && !search_showed && !settings_showed){
		if (shift_pressed){
			if (e.keyCode == 70){
				if (!show_event){
					search_show()
				}
			}
			if (e.keyCode == 78){
				if (!show_event){
					show_more()
					new_folder()
					document.getElementById('name').focus()
				}
			}
			if (ierarhy_array != null){
				if (ierarhy_array['folders'].length>0 || ierarhy_array['files'].length>0){
					if (selected_objs.length>0){
						temp_selected_objs = await eel.sort_this(selected_objs)();
						if (e.keyCode == 40){
							cur_el = [temp_selected_objs[temp_selected_objs.length-1][0],temp_selected_objs[temp_selected_objs.length-1][1]]
							//Вниз
							elem_pos = ierarhy_array[cur_el[0]+"s"].indexOf(cur_el[1])
							if (elem_pos == ierarhy_array[cur_el[0]+"s"].length-1){
								if (cur_el[0] == "folder"){
									if (ierarhy_array["files"].length>0){
										select("file", ierarhy_array["files"][0])
									}
								}
							}
							else{
								select(cur_el[0], ierarhy_array[cur_el[0]+"s"][elem_pos+1])
							}
							
						}
						if (e.keyCode == 38){
							cur_el = [temp_selected_objs[0][0],temp_selected_objs[0][1]]
							//Вверх
							elem_pos = ierarhy_array[cur_el[0]+"s"].indexOf(cur_el[1])
							if (elem_pos == 0){
								if (cur_el[0] == "file"){
									if (ierarhy_array["folders"].length>0){
										select("folder", ierarhy_array["folders"][ierarhy_array["folders"].length-1])
									}
								}
							}
							else{
								select(cur_el[0], ierarhy_array[cur_el[0]+"s"][elem_pos-1])
							}
						}
					}
					if (e.keyCode == 65){
						selected_objs = []
						for (j=0;j<ierarhy_array['folders'].length;j++){
							selected_objs.push(["folder",ierarhy_array['folders'][j]])
							document.getElementById("folder"+":"+ierarhy_array['folders'][j]).classList.add("selected_folder");
						}
						for (i=0;i<ierarhy_array['files'].length;i++){
							selected_objs.push(["file",ierarhy_array['files'][i]])
							document.getElementById("file"+":"+ierarhy_array['files'][i]).classList.add("selected_file");
						}
						show_move_manu()
					}
				}
			}
		}
		if (e.keyCode == 46){
			if (selected_objs.length>0){
				delete_selected()
			}
		}
	}
}
async function delete_selected(){
	if (confirm(LANGUAGES[global_lang].main.confirm_delete1+selected_objs.length+LANGUAGES[global_lang].main.confirm_delete2)){
		let ok_count = 0, fail_count = 0;
		for (i=0;i<selected_objs.length;i++){
			try{
				if (selected_objs[i][0] == "file"){
					const del_res = await eel.delete_file(document.getElementById('path_str').innerHTML + selected_objs[i][1])();
					if (del_res === false){fail_count += 1;}else{ok_count += 1;}
				}
				if (selected_objs[i][0] == "folder"){
					await eel.delete_folder(document.getElementById('path_str').innerHTML + selected_objs[i][1] + "/")();
					ok_count += 1;
				}
			}
			catch(e){
				fail_count += 1;
			}
		}
		build_path();
		memory_used();
		selected_objs = []
		show_move_manu()
		if (fail_count > 0){
			await Warning(main_text("deleted", "Deleted: ") + ok_count + main_text("delete_failed", ", failed: ") + fail_count, 6000);
		}
	}	
}
async function move_more_files(){
	from = document.getElementById("path_str").innerHTML
	to = document.getElementById("move_path").value
	if (to[to.length-1] != "/"){
		to+="/"
	}
	if (from == to){
		return false;
	}
	else{
		for (j=0;j<selected_objs.length;j++){
			if (selected_objs[j][0]=="folder"){
				tmp_pth = from + selected_objs[j][1]

				tmp_ar = await eel.build_path(to)();
				move_mozna = true;
				
				for (let i = 0; i < tmp_ar['folders'].length; i++){
					if (tmp_ar['folders'][i] == selected_objs[j][1]){
						await Warning(LANGUAGES[global_lang].main.folder_exists1+selected_objs[j][1]+LANGUAGES[global_lang].main.folder_exists2)
						move_mozna = false;
						continue;
					}
				}
				
				if (move_mozna){
					await eel.rename_folder(tmp_pth+"/", to+selected_objs[j][1]+"/")();	
				}
			}
			else{
				tmp_pth = from + selected_objs[j][1]

				tmp_ar = await eel.build_path(to)();
				move_mozna = true;
				for (let i = 0; i < tmp_ar['files'].length; i++){
					if (tmp_ar['files'][i] == selected_objs[j][1]){
						await Warning(LANGUAGES[global_lang].main.file_exists1+selected_objs[j][1]+LANGUAGES[global_lang].main.folder_exists2)
						move_mozna = false;
						continue;
					}
				}

				if (move_mozna){
					await eel.rename_file(tmp_pth, to+selected_objs[j][1])();
				}
			}
			
		}
		build_path();
		selected_objs = []
		show_move_manu()
	}
}

settings_showed = false;
async function show_settings(){
	document.getElementById('settings').style.display = "block";
	await new Promise(resolve => setTimeout(resolve, 0));
	document.getElementById('background_disabled').style.pointerEvents =  "none";
	document.getElementById('background').style.filter = "blur(5px)";
	document.getElementById('settings').style.transform = "scale(1)";
	document.getElementById('settings').style.opacity = 1;
	settings_showed = true;
}
async function hide_settings(){
	if (Object.keys(setting_changed).length > 0){
		if (confirm(LANGUAGES[global_lang].main.dont_save)){}
		else{
			return
		}
	}
	document.getElementById('settings').style.transform = "scale(0)";
	document.getElementById('settings').style.opacity = 0;
	document.getElementById('background_disabled').style.pointerEvents =  "auto";
	document.getElementById('background').style.filter = "blur(0px)";
	await new Promise(resolve => setTimeout(resolve, 250));
	document.getElementById('settings').style.display = "none";
	reset_settings()
	settings_showed = false;
}

setting_changed = {}
async function save_settings(){
	keys = Object.keys(setting_changed)
	for (i=0;i<keys.length;i++){
		if (keys[i] == "files_preview"){
			show_preview = setting_changed["files_preview"]
			document.getElementById('files_preview').checked = setting_changed["files_preview"]
			await eel.save_preview_settings(setting_changed["files_preview"])
		}
		if (keys[i] == "lang"){
			global_lang = setting_changed["lang"]
			document.getElementById('lang_select').checked = setting_changed["lang"]
			await change_lang()
		}
	}
	setting_changed = {}
	hide_settings()
}
function reset_settings(){
	document.getElementById('files_preview').checked = show_preview;
	document.getElementById('lang_select').value = global_lang;
	setting_changed = {}
	hide_settings_button()
}
async function reset_settings_default(){
	if (confirm(LANGUAGES[global_lang].main.reset_settings)){
		setting_changed = {}
		setting_changed = {"files_preview": true}
		await save_settings()
	}
}
async function show_save_button(){
	document.getElementById('save_settings').style.display = "block";
	await new Promise(resolve => setTimeout(resolve, 0));
	document.getElementById('save_settings').style.transform = "scale(1)";
	document.getElementById('save_settings').style.opacity = 1;
}
async function hide_settings_button(){
	document.getElementById('save_settings').style.transform = "scale(0)";
	document.getElementById('save_settings').style.opacity = 0;
	await new Promise(resolve => setTimeout(resolve, 300));
	document.getElementById('save_settings').style.display = "none";
}


function files_preview_swith(){
	setting_changed['files_preview'] = document.getElementById('files_preview').checked;
	if (setting_changed['files_preview'] == show_preview){
		delete setting_changed['files_preview'];
		setTimeout(function() {
			if (Object.keys(setting_changed).length == 0){
				hide_settings_button();
			}
		}, 10)
	}
	else{
		show_save_button();
	}
}

function show_settings_category(category){
	if (category == "general"){
		document.getElementById("general").style.display = "block";
		document.getElementById("other").style.display = "none";
		document.getElementById("personalization").style.display = "none";
	}
	if (category == "personalization"){
		document.getElementById("personalization").style.display = "block";
		document.getElementById("other").style.display = "none";	
		document.getElementById("general").style.display = "none";
	}
	if (category == "other"){
		document.getElementById("other").style.display = "block";	
		document.getElementById("general").style.display = "none";
		document.getElementById("personalization").style.display = "none";
	}
}

function lang_select_(){
	setting_changed['lang'] = document.getElementById('lang_select').value;
	if (setting_changed['lang'] == global_lang){
		delete setting_changed['lang'];
		setTimeout(function() {
			if (Object.keys(setting_changed).length == 0){
				hide_settings_button();
			}
		}, 10)
	}
	else{
		show_save_button();
	}
}

async function change_lang(){
	if (global_lang == "RU"){
		await eel.change_lang("RU");
	}
	if (global_lang == "EN"){
		await eel.change_lang("EN");
	}
	load_lang()
}

async function load_lang(){
	document.getElementById("Settings_header").innerHTML = LANGUAGES[global_lang].main.settings
	document.getElementById("general_header").innerHTML = LANGUAGES[global_lang].main.general_header
	document.getElementById("personalization_header").innerHTML = LANGUAGES[global_lang].main.personalization_header
	document.getElementById("other_header").innerHTML = LANGUAGES[global_lang].main.other_header
	
	document.getElementById("general_header2").innerHTML = LANGUAGES[global_lang].main.general_header
	document.getElementById("personalization_header2").innerHTML = LANGUAGES[global_lang].main.personalization_header
	document.getElementById("other_header2").innerHTML = LANGUAGES[global_lang].main.other_header

	document.getElementById("files_preview_text").innerHTML = LANGUAGES[global_lang].main.files_preview
	document.getElementById("files_preview_title").title = LANGUAGES[global_lang].main.files_preview_description

	document.getElementById("dark_theme_title1").title = LANGUAGES[global_lang].main.dark_theme

	document.getElementById("reset_settings").innerHTML = LANGUAGES[global_lang].main.reset
	document.getElementById("reset_settings").title = LANGUAGES[global_lang].main.reset_description

	document.getElementById("save_settings").innerHTML = LANGUAGES[global_lang].main.save

	////////////////

	document.getElementById("download").innerHTML = LANGUAGES[global_lang].main.download
	document.getElementById("gotofile_button").innerHTML = LANGUAGES[global_lang].main.open

	document.getElementById("search_title").innerHTML =  LANGUAGES[global_lang].main.search
	document.getElementById("search_input").placeholder = LANGUAGES[global_lang].main.search_description
	try{document.getElementById("search_hint").innerHTML = LANGUAGES[global_lang].main.search_description;}catch(e){}
	document.getElementById("empty").innerHTML = LANGUAGES[global_lang].main.search_empty

	document.getElementById("sortirovka").innerHTML = LANGUAGES[global_lang].main.sort
	document.getElementById("by_alphabet_text").innerHTML = LANGUAGES[global_lang].main.by_alphabet
	document.getElementById("by_date_text").innerHTML = LANGUAGES[global_lang].main.by_date

	////////////////

	document.getElementById("more_button").title = LANGUAGES[global_lang].main.more
	document.getElementById("create").title = LANGUAGES[global_lang].main.create_folder	
	document.getElementById("name").placeholder = LANGUAGES[global_lang].main.create_folder

	document.getElementById("search_but").title = LANGUAGES[global_lang].main.search
	document.getElementById("clear").title = LANGUAGES[global_lang].main.delete_emptys


	document.getElementById("dark_mode").title = LANGUAGES[global_lang].main.dark_theme_off
	document.getElementById("settins_but").title = LANGUAGES[global_lang].main.settings
	
	document.getElementById("move_button").title = LANGUAGES[global_lang].main.move
	document.getElementById("move_path").placeholder = LANGUAGES[global_lang].main.move_path
	document.getElementById("move_files_disabled").value = LANGUAGES[global_lang].main.move_path_disabled
	document.getElementById("delete_button").title = LANGUAGES[global_lang].main.delete

	document.getElementById("upload_button").innerHTML = LANGUAGES[global_lang].main.upload
	document.getElementById("lang_text").innerHTML = LANGUAGES[global_lang].main.lang_text

	document.getElementById("memory_used_text").innerHTML = LANGUAGES[global_lang].main.memory_used
	// --- строки нового интерфейса (сайдбар, значки, пакетные операции) ---
	try{
		document.getElementById("sidebar_title").innerHTML = LANGUAGES[global_lang].main.sidebar_title
		document.getElementById("create_label").innerHTML = LANGUAGES[global_lang].main.create_folder
		document.getElementById("clear_label").innerHTML = LANGUAGES[global_lang].main.delete_emptys
		document.getElementById("upload_folder_button").innerHTML = LANGUAGES[global_lang].main.upload_folder
		document.getElementById("upload_multiple_button").innerHTML = LANGUAGES[global_lang].main.upload_multiple
		document.getElementById("download_selected_button").title = LANGUAGES[global_lang].main.download_selected
		document.getElementById("temp_folder_text").innerHTML = LANGUAGES[global_lang].main.temp_folder
		document.getElementById("temp_folder_choose").innerHTML = LANGUAGES[global_lang].main.temp_folder_choose
		document.getElementById("temp_folder_reset").innerHTML = LANGUAGES[global_lang].main.reset
		document.getElementById("temp_folder_default").innerHTML = LANGUAGES[global_lang].main.temp_folder_default
		/* строки очереди и связанных настроек */
		queue_apply_lang();
		/* уже нарисованные значки 📁/📦 — обновляем подсказки под новый язык */
		document.querySelectorAll('.entry_badges').forEach(function(b){
			b.title = badge_title_for(b.innerHTML);
		});
	}
	catch(e){}
	memory_used()
	try{document.getElementById('empty_brows').innerHTML = LANGUAGES[global_lang].main.search_empty}catch{}
}

// Temp folder functions
async function load_temp_folder() {
	var temp_path = await eel.get_temp_folder_setting()();
	if (temp_path) {
		document.getElementById('temp_folder_path').value = temp_path;
	}
}

async function select_temp_folder() {
	var folder = await eel.get_temp_folder()();
	if (folder) {
		document.getElementById('temp_folder_path').value = folder;
		await eel.save_temp_folder(folder)();
		await eel.load_temp_folder_setting()();
		alert('Папка для временных файлов изменена: ' + folder);
	}
}

async function clear_temp_folder() {
	document.getElementById('temp_folder_path').value = '';
	await eel.save_temp_folder('')();
	await eel.load_temp_folder_setting()();
	alert('Сброшено на системную папку по умолчанию');
}

/* ==========================================================================
   РЕДИЗАЙН: сайдбар с корневыми папками, изменение ширины сайдбара мышкой
   и счётчик выделенных файлов в статус-баре.
   Существующую логику не меняет — только дополняет её.
   ========================================================================== */

/* --- Ширина сайдбара: тянется мышкой, двойной клик — сброс --- */
function set_sidebar_width(w){
	w = Math.min(520, Math.max(200, w));
	document.documentElement.style.setProperty('--sidebar-width', Math.round(w) + 'px');
}

function init_sidebar_resizer(){
	const resizer = document.getElementById('sidebarResizer');
	if (!resizer){return;}

	const saved = parseInt(localStorage.getItem('tc-sidebar-w') || '', 10);
	if (!isNaN(saved)){set_sidebar_width(saved);}

	let dragging = false;
	resizer.addEventListener('mousedown', function(e){
		dragging = true;
		resizer.classList.add('dragging');
		document.body.classList.add('resizing');
		e.preventDefault();
	});
	window.addEventListener('mousemove', function(e){
		if (!dragging){return;}
		set_sidebar_width(e.clientX);
	});
	window.addEventListener('mouseup', function(){
		if (!dragging){return;}
		dragging = false;
		resizer.classList.remove('dragging');
		document.body.classList.remove('resizing');
		const w = parseInt(getComputedStyle(document.documentElement).getPropertyValue('--sidebar-width'), 10);
		if (!isNaN(w)){localStorage.setItem('tc-sidebar-w', w);}
	});
	resizer.addEventListener('dblclick', function(){
		set_sidebar_width(260);
		localStorage.removeItem('tc-sidebar-w');
	});
}

/* --- Список корневых папок в сайдбаре --- */
sidebar_folders_key = "";
sidebar_building = false;
sidebar_pending = false;

async function build_sidebar(){
	if (sidebar_building){
		/* уже строим — попросим перестроить после завершения,
		   иначе обновление теряется и папка появится только после перезапуска */
		sidebar_pending = true;
		return;
	}
	sidebar_building = true;
	try{
		const root = await eel.build_path("/")();
		const box = document.getElementById('sidebarFolders');
		const shell = document.getElementById('appShell');
		if (!box || root == null || !root['folders']){throw 0;}
		const folders = root['folders'].filter(function(f){return f != "";});
		const key = folders.join("|");

		if (key != sidebar_folders_key){
			sidebar_folders_key = key;
			box.innerHTML = "";
			folders.forEach(function(name){
				const item = document.createElement('button');
				item.type = "button";
				item.className = "nav-item";
				item.dataset.folder = name;

				const img = document.createElement('img');
				img.src = "images/folder.png";
				img.alt = "";

				const label = document.createElement('span');
				label.className = "label";
				label.textContent = name;
				label.title = name;

				item.appendChild(img);
				item.appendChild(label);
				item.addEventListener('click', function(){gotopath('/' + name + '/');});
				box.appendChild(item);
			});
		}

		if (shell){
			if (folders.length > 0){shell.classList.remove('no-sidebar');}
			else{shell.classList.add('no-sidebar');}
		}
		update_sidebar_active();
	}
	catch(e){}
	sidebar_building = false;
	if (sidebar_pending){
		sidebar_pending = false;
		await build_sidebar();
	}
}

function update_sidebar_active(){
	try{
		const path = document.getElementById('path_str').innerHTML;
		const parts = path.split('/').filter(function(p){return p != "";});
		const current = parts.length > 0 ? parts[0] : "";
		const items = document.querySelectorAll('#sidebarFolders .nav-item');
		for (let i = 0; i < items.length; i++){
			if (current != "" && items[i].dataset.folder == current){
				items[i].classList.add('active');
			}
			else{
				items[i].classList.remove('active');
			}
		}
	}
	catch(e){}
}

/* --- Счётчик выделенных файлов в статус-баре --- */
function update_status_bar(){
	try{
		const el = document.getElementById('status_selected');
		if (!el){return;}
		const n = (typeof selected_objs != "undefined" && selected_objs) ? selected_objs.length : 0;
		if (n > 0){
			el.innerHTML = main_text("selected", "Выбрано: ") + n;
			el.style.display = "inline-block";
		}
		else{
			el.innerHTML = "";
			el.style.display = "none";
		}
	}
	catch(e){}
}

/* --- Список папок для перемещения (выпадающий список) --- */
/* Список строится заново при каждом открытии: раньше результат кэшировался по
   именам корневых папок, поэтому новые ПОДпапки в списке не появлялись,
   пока приложение не перезапустишь. */
async function build_move_picker(){
	try{
		const select = document.getElementById('move_picker');
		if (!select){return;}
		const root = await eel.build_path("/")();
		const folders = (root && root['folders']) ? root['folders'].filter(function(f){return f != "";}) : [];
		const current = document.getElementById('path_str').innerHTML;

		const options = [];
		options.push({value: "/", label: "/  (" + main_text("move_root", "корень") + ")"});

		/* Полное дерево папок: любой уровень вложенности (а не только 2 уровня) */
		let tree = [];
		try{tree = await eel.get_folder_tree()() || [];}catch(e){tree = [];}
		tree.forEach(function(full_path){
			if (full_path == current){return;}
			const parts = full_path.replace(/^\/+|\/+$/g, "").split("/");
			const depth = parts.length - 1;
			options.push({value: full_path, label: "      ".repeat(depth) + parts[parts.length - 1]});
		});

		select.innerHTML = "";
		const placeholder = document.createElement('option');
		placeholder.value = "";
		placeholder.innerHTML = main_text("move_picker_title", "Куда переместить?");
		select.appendChild(placeholder);
		options.forEach(function(o){
			if (o.value == current){return;} /* в текущую папку перемещать нечего */
			const opt = document.createElement('option');
			opt.value = o.value;
			opt.textContent = o.label;
			select.appendChild(opt);
		});
		select.value = "";
	}
	catch(e){}
}

/* --- Пакетное скачивание выделенных файлов --- */
batch_download_active = false;
batch_download_total = 0;
batch_download_index = 0;

function batch_progress_ui(show, label){
	const area = document.getElementById('progress_area');
	if (!area){return;}
	area.innerHTML = "";
	if (!show){return;}

	const p = document.createElement('p');
	p.className = "progress_text";

	const span = document.createElement('span');
	span.id = "batch_label";
	span.innerHTML = label || "";
	p.appendChild(span);

	const bar = document.createElement('progress');
	bar.id = "batch_bar";
	bar.max = 100;
	bar.value = 0;
	p.appendChild(bar);

	const txt = document.createElement('a');
	txt.id = "batch_text";
	txt.innerHTML = "0%";
	p.appendChild(txt);

	area.appendChild(p);
}

async function download_selected(){
	const files = selected_objs.filter(function(o){return o[0] == "file";});
	if (files.length == 0){
		await Warning(main_text("pick_files_first", "Select files to download"), 4000);
		return;
	}
	const base = document.getElementById('path_str').innerHTML;
	const dir = await eel.choose_directory(main_text("pick_download_dir", "Save to") + " (" + files.length + ")")();
	if (!dir){return;}

	batch_download_active = true;
	batch_download_total = files.length;
	batch_download_index = 0;
	batch_progress_ui(true, "");

	let ok_count = 0, fail_count = 0;
	for (let i = 0; i < files.length; i++){
		batch_download_index = i + 1;
		const lbl = document.getElementById('batch_label');
		if (lbl){lbl.innerHTML = files[i][1] + " ";}
		const full = base + files[i][1];
		try{
			const is_folder = await eel.is_folder_entry(full)();
			const target = is_folder ? dir : (dir + "/" + files[i][1]);
			const res = await eel.download(full, target)();
			if (res === false){fail_count += 1;}else{ok_count += 1;}
		}
		catch(e){fail_count += 1;}
	}
	batch_download_active = false;
	batch_download_index = 0;
	await Success(main_text("downloaded", "Downloaded: ") + ok_count + (fail_count ? (main_text("download_failed", " · failed: ") + fail_count) : ""), 5000);
	setTimeout(function(){batch_progress_ui(false);}, 2500);
}

/* --- Значки 📁/📦 у названия строки (те же, что в окне предпросмотра) --- */
async function add_entry_badges(row, name){
	try{
		if (!row || row.querySelector('.entry_badges')){return;}
		const badges = await eel.entry_badges(name)();
		if (!badges){return;}
		const span = document.createElement('span');
		span.className = "entry_badges";
		span.innerHTML = badges;
		span.title = badge_title_for(badges);
		row.insertBefore(span, row.querySelector('.functions'));
	}
	catch(e){}
}

/* --- Перевод строк нового интерфейса --- */
function main_text(key, fallback){
	try{
		const value = LANGUAGES[global_lang].main[key];
		if (value === undefined || value === null){return fallback || "";}
		return value;
	}
	catch(e){
		return fallback || "";
	}
}

/* --- Подсказка для значка 📁/📦 --- */
function badge_title_for(badges){
	badges = badges || "";
	if (badges.indexOf("📦") != -1 && badges.indexOf("📁") != -1){
		return main_text("badge_both", "Multi-volume archive of an uploaded folder");
	}
	if (badges.indexOf("📦") != -1){
		return main_text("badge_multi", "Multi-volume archive");
	}
	return main_text("badge_folder", "Uploaded folder");
}

/* ==========================================================================
   ОЧЕРЕДЬ ЗАГРУЗОК
   --------------------------------------------------------------------------
   Все операции идут через eel API очереди (main.py): добавляем пути, смотрим
   статусы, ставим паузу/стоп. Очередь живёт в приложении, поэтому окно можно
   закрыть, а задания продолжат выполняться.
   ========================================================================== */

let queue_dock_open = false;
let queue_refresh_timer = null;
let queue_last_jobs = [];

/* Перевод строк очереди: ключ из LANGUAGES[global_lang].main, иначе — русский фолбэк */
function QL(key, fallback){
	try{
		const pack = LANGUAGES[global_lang] && LANGUAGES[global_lang].main;
		if (pack && pack[key]){return pack[key];}
	}catch(e){}
	return (fallback === undefined) ? key : fallback;
}

function QL_units(){
	return (global_lang === "EN")
		? ["B", "KB", "MB", "GB", "TB"]
		: ["Б", "КБ", "МБ", "ГБ", "ТБ"];
}

function toggle_queue_dock(force){
	const dock = document.getElementById('queueDock');
	if (!dock){return;}
	const open = (typeof force === 'boolean') ? force : !queue_dock_open;
	queue_dock_open = open;
	if (open){
		dock.classList.add('open');
		dock.setAttribute('aria-hidden', 'false');
		queue_refresh();
	}
	else{
		dock.classList.remove('open');
		dock.setAttribute('aria-hidden', 'true');
	}
}

function queue_size_text(bytes){
	if (!bytes){return "";}
	const units = QL_units();
	let value = bytes;
	let unit = 0;
	while (value >= 1024 && unit < units.length - 1){value /= 1024; unit += 1;}
	return (unit === 0 ? Math.round(value) : value.toFixed(value >= 10 ? 0 : 1)) + " " + units[unit];
}

function queue_eta_text(seconds){
	if (!seconds){return "";}
	seconds = Math.round(seconds);
	const en = (global_lang === "EN");
	if (seconds < 60){return seconds + (en ? " s" : " с");}
	if (seconds < 3600){return Math.round(seconds / 60) + (en ? " min" : " мин");}
	return Math.floor(seconds / 3600) + (en ? " h " : " ч ") + Math.round((seconds % 3600) / 60) + (en ? " min" : " мин");
}

function queue_status_text(status){
	const map = {
		queued: QL('queue_status_queued', "в очереди"),
		running: QL('queue_status_running', "в работе"),
		done: QL('queue_status_done', "готово"),
		skipped: QL('queue_status_skipped', "пропущено"),
		failed: QL('queue_status_failed', "ошибка"),
		canceled: QL('queue_status_canceled', "остановлено")
	};
	return map[status] || status;
}

function queue_schedule_refresh(delay){
	if (queue_refresh_timer){return;}
	queue_refresh_timer = setTimeout(function(){
		queue_refresh_timer = null;
		queue_refresh();
	}, delay === undefined ? 350 : delay);
}

async function queue_refresh(){
	let jobs = [];
	try{jobs = await eel.queue_list()();}catch(e){jobs = [];}
	queue_last_jobs = jobs || [];
	queue_render(jobs || []);
	if (queue_dock_open){
		try{queue_render_summary(await eel.queue_summary()());}catch(e){}
	}
	else{
		queue_update_badge(jobs || []);
	}
}

function queue_update_badge(jobs){
	const badge = document.getElementById('queue_badge');
	if (!badge){return;}
	const active = jobs.filter(function(j){
		return j.status === 'queued' || j.status === 'running';
	}).length;
	if (active > 0){
		badge.style.display = "block";
		badge.innerHTML = active > 99 ? "99+" : String(active);
	}
	else{
		badge.style.display = "none";
	}
}

function queue_render_summary(summary){
	const box = document.getElementById('queueSummary');
	const btn = document.getElementById('queue_pause_btn');
	if (!box){return;}
	const counts = (summary && summary.counts) || {};
	const current = summary && summary.current;
	let html = "";
	if (current){
		const size = queue_size_text(current.size);
		const verb = (current.kind === 'download')
			? QL('queue_downloading', "Скачивается")
			: QL('queue_uploading', "Загружается");
		html += "<div><b>" + verb + ":</b> "
			+ (current.name || "") + (size ? " (" + size + ")" : "") + "</div>";
		html += "<div>" + QL('queue_progress', "Прогресс") + ": <b>" + Math.round(current.progress || 0) + "%</b>"
			+ (current.eta ? " · " + QL('queue_left', "осталось") + " ~" + queue_eta_text(current.eta) : "") + "</div>";
	}
	else{
		html += "<div>" + ((summary && summary.paused) ? QL('queue_paused', "Очередь на паузе") : QL('queue_free', "Очередь свободна")) + "</div>";
	}
	const queued = counts.queued || 0;
	const done = counts.done || 0;
	const failed = counts.failed || 0;
	html += "<div>" + QL('queue_in_queue', "В очереди") + ": <b>" + queued + "</b> · "
		+ QL('queue_done_count', "готово") + ": <b>" + done + "</b>"
		+ (failed ? " · " + QL('queue_failed_count', "с ошибкой") + ": <b>" + failed + "</b>" : "") + "</div>";
	box.innerHTML = html;

	if (btn){
		btn.innerHTML = (summary && summary.paused) ? QL('queue_resume', "Продолжить") : QL('queue_pause', "Пауза");
	}
}

function queue_render(jobs){
	const list = document.getElementById('queueList');
	if (!list){return;}
	queue_update_badge(jobs);

	const ongoing = jobs.filter(function(j){
		return j.status === 'running' || j.status === 'queued' || j.status === 'failed' || j.status === 'canceled';
	});
	const finished = jobs.filter(function(j){
		return j.status === 'done' || j.status === 'skipped';
	});
	const visible = ongoing.concat(finished.slice(-30));

	if (visible.length === 0){
		list.innerHTML = "<div class='queue-summary'>" + QL('queue_empty', "Пока пусто. Добавьте файлы или папки — они встанут в очередь.") + "</div>";
		return;
	}

	list.innerHTML = "";
	visible.forEach(function(job){
		list.appendChild(queue_build_item(job));
	});
}

function queue_build_item(job){
	const item = document.createElement('div');
	item.className = 'queue-item ' + job.status;
	item.id = "queue_item_" + job.id;

	const top = document.createElement('div');
	top.className = 'queue-item-top';

	const name = document.createElement('div');
	name.className = 'queue-item-name';
	name.title = job.path || "";
	name.innerHTML = (job.kind === 'download' ? "⬇ " : "") + (job.name || "");
	top.appendChild(name);

	const meta = document.createElement('div');
	meta.className = 'queue-item-meta';
	let metaText = queue_status_text(job.status);
	if (job.size){metaText += " · " + queue_size_text(job.size);}
	if (job.status === 'running'){
		metaText = Math.round(job.progress || 0) + "%";
		if (job.eta){metaText += " · " + queue_eta_text(job.eta);}
	}
	meta.innerHTML = metaText;
	top.appendChild(meta);

	item.appendChild(top);

	if (job.status === 'running' || job.status === 'queued'){
		const bar = document.createElement('div');
		bar.className = 'queue-item-bar';
		const fill = document.createElement('div');
		fill.className = 'queue-item-fill';
		fill.style.width = (job.status === 'running' ? (job.progress || 0) : 0) + "%";
		bar.appendChild(fill);
		item.appendChild(bar);
	}

	if (job.error){
		const err = document.createElement('div');
		err.className = 'queue-item-error';
		err.innerHTML = job.error;
		item.appendChild(err);
	}

	const actions = document.createElement('div');
	actions.className = 'queue-item-actions';

	if (job.status === 'queued'){
		actions.appendChild(queue_make_action(QL('queue_action_up', "Выше"), function(){eel.queue_move_up(job.id)().then(queue_refresh);}));
		actions.appendChild(queue_make_action(QL('queue_action_remove', "Убрать"), function(){eel.queue_remove(job.id)().then(queue_refresh);}));
	}
	if (job.status === 'failed' || job.status === 'canceled' || job.status === 'skipped'){
		actions.appendChild(queue_make_action(QL('queue_action_retry', "Повторить"), function(){eel.queue_retry(job.id)().then(queue_refresh);}));
	}
	if (job.status === 'done' || job.status === 'failed' || job.status === 'skipped' || job.status === 'canceled'){
		actions.appendChild(queue_make_action(QL('queue_action_hide', "Скрыть"), function(){
			eel.queue_hide(job.id)().then(queue_refresh);
		}));
	}

	if (actions.children.length > 0){item.appendChild(actions);}
	return item;
}

function queue_make_action(label, handler){
	const btn = document.createElement('button');
	btn.type = "button";
	btn.innerHTML = label;
	btn.onclick = handler;
	return btn;
}

function queue_current_path(){
	const el = document.getElementById('path_str');
	const path = el ? el.innerHTML : "/";
	if (!path){return "/";}
	return path.endsWith("/") ? path : path + "/";
}

async function queue_add_paths(paths){
	if (!paths || paths.length === 0){return 0;}
	let result = [];
	try{
		result = await eel.queue_add(paths, queue_current_path(), "upload", "ui")();
	}
	catch(e){
		const text = (e && e.message) ? e.message : String(e);
		try{Warning(main_text("queue_add_error", "Не удалось добавить в очередь: ") + text);}catch(err){}
		return 0;
	}
	queue_schedule_refresh(0);
	return (result || []).length;
}

var queue_dialog_busy = false;

async function queue_add_files(){
	if (queue_dialog_busy){return;}
	queue_dialog_busy = true;
	try{
		const files = await eel.get_path()();
		if (files && files.length){
			const count = await queue_add_paths(Array.from(files));
			if (count){notify_queue_added(count);}
		}
	}catch(e){}
	setTimeout(function(){queue_dialog_busy = false;}, 200);
}

async function queue_add_folder(){
	if (queue_dialog_busy){return;}
	queue_dialog_busy = true;
	try{
		const folder = await eel.get_folder()();
		if (folder){
			const count = await queue_add_paths([folder]);
			if (count){notify_queue_added(count);}
		}
	}catch(e){}
	setTimeout(function(){queue_dialog_busy = false;}, 200);
}

async function queue_add_multi(){
	if (queue_dialog_busy){return;}
	queue_dialog_busy = true;
	try{
		const items = await eel.get_multiple_items()();
		if (items && items.length){
			const count = await queue_add_paths(Array.from(items));
			if (count){notify_queue_added(count);}
		}
	}catch(e){}
	setTimeout(function(){queue_dialog_busy = false;}, 200);
}

function notify_queue_added(count){
	try{
		Warning(QL('queue_added_prefix', "В очередь добавлено: ") + count);
	}catch(e){}
}

function show_paths_modal(){
	const modal = document.getElementById('paths_modal');
	if (!modal){return;}
	modal.style.display = "flex";
	const input = document.getElementById('paths_input');
	if (input){input.focus();}
}

function hide_paths_modal(){
	const modal = document.getElementById('paths_modal');
	if (modal){modal.style.display = "none";}
}

async function submit_paths_modal(){
	const input = document.getElementById('paths_input');
	if (!input){return;}
	const lines = input.value.split(/\r?\n/);
	const paths = [];
	lines.forEach(function(line){
		let value = line.trim();
		if (!value){return;}
		value = value.replace(/^"+|"+$/g, "");
		paths.push(value);
	});
	if (paths.length === 0){
		hide_paths_modal();
		return;
	}
	const count = await queue_add_paths(paths);
	input.value = "";
	hide_paths_modal();
	if (count){notify_queue_added(count);}
}

async function queue_pause_toggle(){
	try{
		const summary = await eel.queue_summary()();
		if (summary && summary.paused){
			await eel.queue_resume()();
		}
		else{
			await eel.queue_pause()();
		}
	}
	catch(e){}
	queue_schedule_refresh(0);
}

async function queue_stop_click(){
	try{await eel.queue_stop()();}catch(e){}
	queue_schedule_refresh(0);
}

async function queue_clear_click(){
	try{await eel.queue_clear()();}catch(e){}
	queue_schedule_refresh(0);
}

/* События из Python (queue_on_event) */
window.addEventListener('tg-queue-event', function(event){
	const payload = event.detail || {};
	if (payload.type === 'finished' && payload.status === 'done'){
		/* Новый файл появился в облаке — обновляем список */
		setTimeout(function(){build_path(); memory_used(); build_sidebar();}, 400);
	}
	queue_schedule_refresh(payload.type === 'progress' ? 600 : 250);
});

async function notify_saved_switch(){
	const box = document.getElementById('notify_saved');
	if (!box){return;}
	try{
		const value = await eel.save_notify_setting(box.checked)();
		box.checked = !!value;
	}
	catch(e){}
}

/* Тексты панели очереди и связанных настроек под текущий язык */
function queue_apply_lang(){
	const set = function(id, text){
		const el = document.getElementById(id);
		if (el && text){el.innerHTML = text;}
	};
	const setTitle = function(id, text){
		const el = document.getElementById(id);
		if (el && text){el.title = text;}
	};

	setTitle('queue_button', QL('queue_badge_hint', "Очередь загрузок"));
	set('queue_dock_title', QL('queue_title', "Очередь загрузок"));
	setTitle('queue_close_btn', QL('queue_close', "Закрыть"));
	set('queue_pause_btn', QL('queue_pause', "Пауза"));
	set('queue_stop_btn', QL('queue_stop', "Стоп"));
	set('queue_clear_btn', QL('queue_clear', "Очистить"));

	set('queue_add_files_btn', QL('queue_add_files', "+ файлы"));
	setTitle('queue_add_files_btn', QL('queue_add_files_hint', "Добавить файлы в текущую папку"));
	set('queue_add_folder_btn', QL('queue_add_folder', "+ папка"));
	setTitle('queue_add_folder_btn', QL('queue_add_folder_hint', "Добавить папку (одним архивом)"));
	set('queue_add_multi_btn', QL('queue_add_multi', "+ выборочно"));
	setTitle('queue_add_multi_btn', QL('queue_add_multi_hint', "Выбрать несколько файлов и папок"));
	set('queue_add_list_btn', QL('queue_add_list', "+ список"));
	setTitle('queue_add_list_btn', QL('queue_add_list_hint', "Вставить список путей"));

	set('paths_title', QL('queue_paths_title', "Пути для очереди"));
	set('paths_hint', QL('queue_paths_hint', "По одному пути в строке."));
	set('paths_cancel_btn', QL('queue_paths_cancel', "Отмена"));
	set('paths_add_btn', QL('queue_paths_add', "В очередь"));

	set('notify_saved_text', QL('notify_saved', "Уведомления в «Избранное»"));
	setTitle('notify_saved_title', QL('notify_saved_hint', ""));

	set('folder_compression_text', QL('folder_compression', "Сжатие папок:"));
	set('folder_compression_hint', QL('folder_compression_hint', ""));

	const select = document.getElementById('folder_compression_select');
	if (select){
		const labels = {
			fast: QL('folder_compression_fast', "Быстрое (рекомендуется)"),
			max: QL('folder_compression_max', "Максимальное"),
			store: QL('folder_compression_store', "Без сжатия")
		};
		Array.prototype.forEach.call(select.options, function(option){
			if (labels[option.value]){option.textContent = labels[option.value];}
		});
	}

	try{queue_refresh();}catch(e){}
}

async function queue_init(){
	try{
		const enabled = await eel.get_notify_setting()();
		const box = document.getElementById('notify_saved');
		if (box){box.checked = !!enabled;}
	}catch(e){}
	try{
		const jobs = await eel.queue_list()();
		queue_update_badge(jobs || []);
	}catch(e){}
}

/* --- Сжатие папок (настройка) --- */
async function load_folder_compression(){
	try{
		const value = await eel.get_folder_compression()();
		const select = document.getElementById('folder_compression_select');
		if (select && value){select.value = value;}
	}
	catch(e){}
}

async function folder_compression_changed(){
	const select = document.getElementById('folder_compression_select');
	if (!select){return;}
	try{
		await eel.save_folder_compression(select.value)();
	}
	catch(e){}
}
