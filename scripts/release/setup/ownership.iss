// Management belongs to the stable parent. Only Player is exchanged by the updater.
const
  AppKey = '{#AppKey}';
  Reparse = $400;
  Missing = $FFFFFFFF;
var
  OldIndex, MenuHash, DesktopHash: String;
  Before, NextFiles: TArrayOfString;
  Activated, Saved, Completed: Boolean;

function Attributes(Name: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function Root: String;
begin
  Result := RemoveBackslashUnlessRoot(ExpandFileName(ExpandConstant('{app}')));
end;

function At(const Name: String): String;
begin
  Result := Root + '\' + Name;
end;

function Below(const Dir, Base: String): Boolean;
begin
  Result := Pos(Lowercase(AddBackslash(Base)), Lowercase(AddBackslash(Dir))) = 1;
end;

function Plain(Name: String): Boolean;
var
  Up: String;
  Flags: LongWord;
begin
  Result := False;
  repeat
    Flags := Attributes(Name);
    if (Flags <> Missing) and ((Flags and Reparse) <> 0) then Exit;
    Up := ExtractFileDir(Name);
    if Up = Name then Break;
    Name := Up;
  until False;
  Result := True;
end;

function Match(const FileName, Hash: String): Boolean;
begin
  Result := False;
  if not FileExists(FileName) or not Plain(FileName) then Exit;
  try
    Result := CompareText(GetSHA256OfFile(FileName), Hash) = 0;
  except
    Result := False;
  end;
end;

function Hashed(const Data: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  if Length(Data) <> 64 then Exit;
  for I := 1 to 64 do if Pos(Data[I], '0123456789abcdef') = 0 then Exit;
  Result := True;
end;

function ListName(const Id: String): String;
begin
  Result := At('Maintenance\' + Id + '.lst');
end;

function Item(const Line: String): String;
begin
  Result := Copy(Line, 67, MaxInt);
  StringChangeEx(Result, '/', '\', True);
end;

function ReadIndex(const Id: String; var Lines: TArrayOfString): Boolean;
var
  I: Integer;
  Name: String;
begin
  Result := False;
  if not Hashed(Id) or not Match(ListName(Id), Id) then Exit;
  if not LoadStringsFromFile(ListName(Id), Lines) then Exit;
  if (GetArrayLength(Lines) < 1) or (GetArrayLength(Lines) > 61000) then Exit;
  for I := 0 to GetArrayLength(Lines)-1 do begin
    Name := Item(Lines[I]);
    if (Copy(Lines[I], 65, 2) <> '  ') or not Hashed(Copy(Lines[I], 1, 64))
       or ((Pos('Player\', Name) <> 1) and (Pos('Player.qonic-update\', Name) <> 1))
       or (Pos('..\', Name) > 0) or (Pos('.\', Name) > 0) or (Pos(' \', Name) > 0)
       or (Pos(':', Name) > 0) or (Pos('*', Name) > 0) or (Pos('?', Name) > 0)
       or (ExpandFileName(At(Name)) <> At(Name)) then Exit;
  end;
  Result := True;
end;

// Count only after the root and ownership record have been established. Never follow links.
function CountFiles(const Folder: String; Depth: Integer): Integer;
var
  E: TFindRec;
begin
  Result := 0;
  if (Depth > 28) or not Plain(Folder) then begin Result := 999999; Exit; end;
  if FindFirst(Folder + '\*', E) then try
    repeat
      if (E.Name <> '.') and (E.Name <> '..') then begin
        if (E.Attributes and Reparse) <> 0 then begin Result := 999999; Exit; end;
        if (E.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
          Result := Result + CountFiles(Folder + '\' + E.Name, Depth+1)
        else Result := Result + 1;
        if Result > 61000 then Exit;
      end;
    until not FindNext(E);
  finally
    FindClose(E);
  end;
end;

function HasContents(const Folder: String): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if FindFirst(AddBackslash(Folder) + '*', Entry) then try
    repeat
      if (Entry.Name <> '.') and (Entry.Name <> '..') then begin Result := True; Exit; end;
    until not FindNext(Entry);
  finally
    FindClose(Entry);
  end;
end;

function MatchesTree(const Lines: TArrayOfString; const Folder: String; AllowMissing: Boolean): Boolean;
var
  I, Known: Integer;
  Name, Target: String;
begin
  Result := False;
  Known := 0;
  for I := 0 to GetArrayLength(Lines)-1 do begin
    Name := Item(Lines[I]);
    if Pos('Player\', Name) = 1 then begin
      Target := Folder + Copy(Name, 7, MaxInt);
      if FileExists(Target) then begin
        if not Match(Target, Copy(Lines[I], 1, 64)) then Exit;
        Known := Known + 1;
      end else if not AllowMissing then Exit;
    end;
  end;
  Result := (Known = CountFiles(Folder, 0));
end;

procedure ReleaseFiles(const Lines: TArrayOfString; const Folder: String; WithUpdate: Boolean);
var
  I: Integer;
  Name, Target, Parent: String;
begin
  for I := GetArrayLength(Lines)-1 downto 0 do begin
    Name := Item(Lines[I]);
    if Pos('Player\', Name) = 1 then Target := Folder + Copy(Name, 7, MaxInt)
    else if WithUpdate then Target := At(Name)
    else Continue;
    if (Attributes(Target) = Missing) or
        (Match(Target, Copy(Lines[I], 1, 64)) and DeleteFile(Target)) then begin
      Parent := ExtractFileDir(Target);
      while (Parent <> Root) and Below(Parent, Root) and Plain(Parent) do begin
        if not RemoveDir(Parent) then Break;
        Parent := ExtractFileDir(Parent);
      end;
    end;
  end;
  if Plain(Folder) then RemoveDir(Folder);
end;

function Registered: Boolean;
var
  Location: String;
begin
  Result := RegQueryStringValue(HKCU64, AppKey, 'InstallLocation', Location)
    and (CompareText(RemoveBackslashUnlessRoot(Location), Root) = 0)
    and RegQueryStringValue(HKCU64, AppKey, 'QonicIndex', OldIndex)
    and ReadIndex(OldIndex, Before);
end;

function Idle: Boolean;
var
  I, Code: Integer;
  Exe: String;
begin
  Result := False;
  if CheckForMutexes('Local\{#ProductId}.Updating') then Exit;
  if CheckForMutexes('Local\{#ProductId}.Running') then begin
    if OldIndex <> '' then begin
      Exe := At('Player\QonicPlayer.exe');
      for I := 0 to GetArrayLength(Before)-1 do
        if (Item(Before[I]) = 'Player\QonicPlayer.exe') and Match(Exe, Copy(Before[I], 1, 64)) then begin
          Exec(Exe, '--request-exit', ExtractFileDir(Exe), SW_SHOWNORMAL, ewNoWait, Code);
          Break;
        end;
    end;
    Exit;
  end;
  Result := True;
end;

function BusyMessage: String;
begin
  Result := '请等待导出、更新、扫描和扩展操作结束，在播放器中确认退出或从托盘退出后重试。';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Parent, Music, Test, OldVersion: String;
  Free, Total, OldNumber, NewNumber: Int64;
begin
  OldIndex := '';
  Result := '请选择本机可写的独立子目录，避开磁盘根目录、音乐目录、个人档案和链接。';
  Music := ExpandConstant('{userdocs}\My Music');
  RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders', 'My Music', Music);
  if Length(Root) > {#MaxRoot} then begin
    Result := '安装路径过长。为确保后续升级和恢复，请选择不超过 {#MaxRoot} 个字符的安装位置。';
    Exit;
  end;
  if (Length(Root) < 4) or (Root[2] <> ':')
     or not Plain(Root) or Below(Root, ExpandConstant('{localappdata}\CherryQ Studio'))
     or Below(Root, (GetEnv('USERPROFILE') + '\Music')) or Below(Root, Music)
     or (Pos('\..\', Root) > 0) or FileExists(Root) then Exit;
  if not Plain(At('Maintenance')) or not Plain(At('Player')) or not Plain(At('Player.qonic-update'))
     or (Attributes(At('Incoming')) <> Missing) or (Attributes(At('Retired')) <> Missing) then begin
    Result := '安装目录存在未完成的操作或链接。请先保留现场并核对原程序。';
    Exit;
  end;
  Parent := Root;
  while not DirExists(Parent) do begin
    if ExtractFileDir(Parent) = Parent then Exit;
    Parent := ExtractFileDir(Parent);
  end;
  if RegKeyExists(HKCU64, AppKey) then begin
    Result := '已有安装。请使用原安装目录并保留其中的维护文件，或先从 Windows 设置卸载。';
    if not Registered then Exit;
    // Inno replaces the entire uninstall key on repair. Retain our exact link receipts.
    RegQueryStringValue(HKCU64, AppKey, 'QonicDesktop', DesktopHash);
    RegQueryStringValue(HKCU64, AppKey, 'QonicMenu', MenuHash);
    if not RegQueryStringValue(HKCU64, AppKey, 'DisplayVersion', OldVersion)
        or not StrToVersion(OldVersion, OldNumber) or not StrToVersion('{#Version}', NewNumber) then Exit;
    if ComparePackedVersion(OldNumber, NewNumber) > 0 then begin
      Result := '已安装版本更高。为保护资料，不支持直接降级。';
      Exit;
    end;
  end else if HasContents(Root) then begin
    Result := '这个文件夹已有其他文件。请新建一个空的 Qonic Player 子目录。';
    Exit;
  end;
  if not Idle then begin Result := BusyMessage; Exit; end;
  Result := '可用空间不足。请为程序留出 {#SpaceMB} MiB，并保留至少 128 MiB 临时空间。';
  if not GetSpaceOnDisk64(Parent, Free, Total) or (Free < {#NeedBytes})
     or not GetSpaceOnDisk64(ExpandConstant('{tmp}'), Free, Total) or (Free < 134217728) then Exit;
  Result := '无法写入该位置。请选择当前用户可写的目录。';
  Test := AddBackslash(Parent) + 'QonicWriteTest-' + IntToStr(Random(2147483647));
  if not CreateDir(Test) or not RemoveDir(Test) then Exit;
  if OldIndex <> '' then begin
    WizardForm.StatusLabel.Caption := '正在核实原程序…';
    if not MatchesTree(Before, At('Player'), True) then begin
      Result := '程序文件已改动或含有其他内容。请备份这些文件后重试，安装程序不会覆盖它们。';
      Exit;
    end;
    if CountFiles(At('Player.qonic-update\next'), 0) <> 0 then begin
      Result := '请在播放器中完成或移除待安装的更新包后再安装。';
      Exit;
    end;
  end;
  Result := '';
end;

procedure ActivatePayload;
begin
  WizardForm.StatusLabel.Caption := '正在验证 Qonic Player…';
  if not ReadIndex('{#Index}', NextFiles) or not MatchesTree(NextFiles, At('Incoming'), False) then
    RaiseException('程序内容校验失败，原版本保留。');
  if CheckForMutexes('Local\{#ProductId}.Running,Local\{#ProductId}.Updating') then
    RaiseException(BusyMessage);
  if DirExists(At('Player')) then begin
    if (OldIndex = '') or not RenameFile(At('Player'), At('Retired')) then
      RaiseException('原程序正在使用。请关闭播放器后重试。');
    Saved := True;
  end;
  if not RenameFile(At('Incoming'), At('Player')) then begin
    if Saved and RenameFile(At('Retired'), At('Player')) then Saved := False;
    RaiseException('无法启用新版，原程序保留。');
  end;
  Activated := True;
end;

procedure UndoActivation;
begin
  if Activated and not DirExists(At('Incoming')) then begin
    if RenameFile(At('Player'), At('Incoming')) then
      ReleaseFiles(NextFiles, At('Incoming'), False);
  end;
  if Saved and not DirExists(At('Player')) then RenameFile(At('Retired'), At('Player'));
end;

procedure RetirePayload;
begin
  if Saved then ReleaseFiles(Before, At('Retired'), True);
  if (OldIndex <> '') and (OldIndex <> '{#Index}') and Match(ListName(OldIndex), OldIndex) then
    DeleteFile(ListName(OldIndex));
end;

function CanRemove: Boolean;
begin
  Result := Registered;
  if not Result then begin
    SuppressibleMsgBox('无法确认安装归属，请先检查维护文件。未移除程序或个人资料。', mbError, MB_OK, IDOK);
    Exit;
  end;
  Result := Idle;
  if not Result then SuppressibleMsgBox(BusyMessage, mbInformation, MB_OK, IDOK);
end;

procedure RemoveOwned;
begin
  ReleaseFiles(Before, At('Player'), True);
  if Match(ListName(OldIndex), OldIndex) then DeleteFile(ListName(OldIndex));
  RegDeleteValue(HKCU64, AppKey, 'QonicIndex');
end;
