// HKCU only. Never write Explorer's UserChoice, audio defaults or other applications' keys.
const
  Prefix = '';
  Classes = Prefix + 'Software\Classes\';
  Capabilities = 'Software\CherryQ Studio\Qonic Player\Capabilities';
  RegisteredApps = Prefix + 'Software\RegisteredApplications';
  ProgramTitle = 'Qonic Player';
  ExtId = 'CherryQ.QonicPlayer.Extension';
  AudioId = 'CherryQ.QonicPlayer.Audio';

function OpenCommand(const Switch: String): String;
begin
  Result := '"' + At('Player\QonicPlayer.exe') + '" --open-' + Switch + ' "%1"';
end;

function ValueIs(const Key, Name, Expected: String): Boolean;
var
  Current: String;
begin
  Result := RegQueryStringValue(HKCU64, Key, Name, Current) and (Current = Expected);
end;

procedure RemoveExact(const Key, Name, Expected: String);
begin
  if ValueIs(Key, Name, Expected) then begin
    RegDeleteValue(HKCU64, Key, Name);
    RegDeleteKeyIfEmpty(HKCU64, Key);
  end;
end;

function DefineType(const Id, Title, Switch: String; Enable: Boolean): Boolean;
var
  Key, Cmd, Icon: String;
begin
  Key := Classes + Id;
  Cmd := OpenCommand(Switch);
  Icon := '"' + At('Player\QonicPlayer.exe') + '",0';
  Result := ValueIs(Key + '\shell\open\command', '', Cmd);
  if Enable then begin
    if not Result and RegKeyExists(HKCU64, Key) then Exit;
    RegWriteStringValue(HKCU64, Key, '', Title);
    RegWriteStringValue(HKCU64, Key + '\DefaultIcon', '', Icon);
    Result := RegWriteStringValue(HKCU64, Key + '\shell\open\command', '', Cmd);
  end else if Result then begin
    RemoveExact(Key + '\shell\open\command', '', Cmd);
    RegDeleteKeyIfEmpty(HKCU64, Key + '\shell\open');
    RegDeleteKeyIfEmpty(HKCU64, Key + '\shell');
    RemoveExact(Key + '\DefaultIcon', '', Icon);
    RemoveExact(Key, '', Title);
  end;
end;

procedure Offer(const Suffix, Id: String; Enable: Boolean);
var
  Key: String;
begin
  Key := Classes + Suffix + '\OpenWithProgids';
  if Enable then begin
    if not RegValueExists(HKCU64, Key, Id) then RegWriteStringValue(HKCU64, Key, Id, '');
  end else begin
    RemoveExact(Key, Id, '');
    RegDeleteKeyIfEmpty(HKCU64, Key);
    RegDeleteKeyIfEmpty(HKCU64, Classes + Suffix);
  end;
end;

procedure ExtensionType(Enable: Boolean);
var
  Key: String;
  Existing: String;
begin
  if not DefineType(ExtId, 'Qonic 扩展安装包', 'extension', Enable) then Exit;
  Key := Classes + '.qonicext';
  Offer('.qonicext', ExtId, Enable);
  if Enable then begin
    if not RegValueExists(HKCU64, Key, '') then begin
      if RegQueryStringValue(HKCR, '.qonicext', '', Existing) and (Existing <> '') then Exit;
      RegWriteStringValue(HKCU64, Key, '', ExtId);
    end;
  end else RemoveExact(Key, '', ExtId);
end;

procedure AudioTypes(Enable: Boolean);
var
  I: Integer;
  Types: TArrayOfString;
  Key, Description: String;
begin
  if not DefineType(AudioId, 'Qonic 音频文件', 'audio', Enable) then Exit;
  Types := StringSplit('.mp3,.flac,.wav,.m4a,.aac,.ogg,.opus', [','], stAll);
  Key := Prefix + Capabilities;
  Description := '使用 Qonic Player 播放本地音乐';
  for I := 0 to GetArrayLength(Types)-1 do begin
    Offer(Types[I], AudioId, Enable);
    if Enable then RegWriteStringValue(HKCU64, Key + '\FileAssociations', Types[I], AudioId)
    else RemoveExact(Key + '\FileAssociations', Types[I], AudioId);
  end;
  if Enable then begin
    RegWriteStringValue(HKCU64, Key, 'ApplicationName', ProgramTitle);
    RegWriteStringValue(HKCU64, Key, 'ApplicationDescription', Description);
    if not RegValueExists(HKCU64, RegisteredApps, ProgramTitle) then
      RegWriteStringValue(HKCU64, RegisteredApps, ProgramTitle, Key);
  end else begin
    RemoveExact(RegisteredApps, ProgramTitle, Key);
    RemoveExact(Key, 'ApplicationName', ProgramTitle);
    RemoveExact(Key, 'ApplicationDescription', Description);
    RegDeleteKeyIfEmpty(HKCU64, Prefix + 'Software\CherryQ Studio\Qonic Player');
    RegDeleteKeyIfEmpty(HKCU64, Prefix + 'Software\CherryQ Studio');
  end;
end;

procedure Shortcut(const Name, Where: String; Enable: Boolean);
var
  Prior, Target, Link: String;
begin
  Target := At('Player\QonicPlayer.exe');
  Link := Where + '\Qonic Player.lnk';
  if RegQueryStringValue(HKCU64, AppKey, Name, Prior) and not Enable then begin
    if Match(Link, Prior) then DeleteFile(Link);
    RegDeleteValue(HKCU64, AppKey, Name);
  end;
  if Enable and not FileExists(Link) then begin
    if not ForceDirectories(Where) then Exit;
    CreateShellLink(Link, ProgramTitle, Target, '', At('Player'), Target, 0, SW_SHOWNORMAL);
    if FileExists(Link) then RegWriteStringValue(HKCU64, AppKey, Name, GetSHA256OfFile(Link));
  end;
end;

procedure Links(Menu, Desktop: Boolean);
begin
  Shortcut('QonicDesktop', ExpandConstant('{userdesktop}'), Desktop);
  Shortcut('QonicMenu', ExpandConstant('{userprograms}'), Menu);
end;

procedure ApplyShell;
begin
  if MenuHash <> '' then RegWriteStringValue(HKCU64, AppKey, 'QonicMenu', MenuHash);
  if DesktopHash <> '' then RegWriteStringValue(HKCU64, AppKey, 'QonicDesktop', DesktopHash);
  Links(WizardIsTaskSelected('startmenu'), WizardIsTaskSelected('desktop'));
  ExtensionType(WizardIsTaskSelected('extensions'));
  AudioTypes(WizardIsTaskSelected('audio'));
end;

procedure ReleaseShell;
begin
  Links(False, False);
  ExtensionType(False);
  AudioTypes(False);
end;
