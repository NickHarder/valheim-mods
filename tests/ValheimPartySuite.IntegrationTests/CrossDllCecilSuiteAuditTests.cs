using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
using Xunit;

namespace ValheimPartySuite.IntegrationTests
{
    /// <summary>
    /// Simultaneous 5-DLL static Mono.Cecil 0.11.6 audit over all 5 compiled net48 Release mod assemblies:
    /// ValheimPropHunt.dll (1.7.0), ValheimTTT.dll (3.6.0), ValheimFlood.dll (1.2.0),
    /// ValheimDeathrun.dll (1.2.0), and ValheimPartyHub.dll (1.1.0).
    /// NEVER loads assembly_valheim.dll or any Unity/game/mod assembly via System.Reflection.
    /// </summary>
    public sealed class CrossDllCecilSuiteAuditTests
    {
        private sealed record ModArtifactSpec(
            string ModId,
            string RelativeDllPath,
            string ExpectedGuid,
            string ExpectedVersion,
            string RpcPrefix,
            string? ZdoPrefix,
            string IconAtlasTypeName,
            bool ForbidGenericQueue,
            bool ForbidMIconsWrite,
            bool AllowHeadlessPairedIsDedicated);

        private static readonly ModArtifactSpec[] SuiteMods =
        {
            new ModArtifactSpec(
                ModId: "PropHunt",
                RelativeDllPath: "valheim-prop-hunt/src/ValheimPropHunt/bin/Release/net48/ValheimPropHunt.dll",
                ExpectedGuid: "com.nharder.valheimprophunt",
                ExpectedVersion: "1.7.0",
                RpcPrefix: "PH_",
                ZdoPrefix: "ph_",
                IconAtlasTypeName: "PropHuntIconAtlas",
                ForbidGenericQueue: false,
                ForbidMIconsWrite: true,
                AllowHeadlessPairedIsDedicated: false),
            new ModArtifactSpec(
                ModId: "TTT",
                RelativeDllPath: "valheim-ttt/src/ValheimTTT/bin/Release/net48/ValheimTTT.dll",
                ExpectedGuid: "com.valheimttt.mod",
                ExpectedVersion: "3.6.0",
                RpcPrefix: "TTT_",
                ZdoPrefix: "ttt_",
                IconAtlasTypeName: "TttIconAtlas",
                ForbidGenericQueue: false,
                ForbidMIconsWrite: false,
                AllowHeadlessPairedIsDedicated: true),
            new ModArtifactSpec(
                ModId: "Flood",
                RelativeDllPath: "valheim-flood/src/ValheimFlood/bin/Release/net48/ValheimFlood.dll",
                ExpectedGuid: "com.nharder.valheimflood",
                ExpectedVersion: "1.2.0",
                RpcPrefix: "VF_",
                ZdoPrefix: "vf_",
                IconAtlasTypeName: "FloodIconAtlas",
                ForbidGenericQueue: true,
                ForbidMIconsWrite: true,
                AllowHeadlessPairedIsDedicated: false),
            new ModArtifactSpec(
                ModId: "Deathrun",
                RelativeDllPath: "valheim-deathrun/src/ValheimDeathrun/bin/Release/net48/ValheimDeathrun.dll",
                ExpectedGuid: "com.nharder.valheimdeathrun",
                ExpectedVersion: "1.2.0",
                RpcPrefix: "DR_",
                ZdoPrefix: "dr_",
                IconAtlasTypeName: "DeathrunIconAtlas",
                ForbidGenericQueue: true,
                ForbidMIconsWrite: true,
                AllowHeadlessPairedIsDedicated: false),
            new ModArtifactSpec(
                ModId: "PartyHub",
                RelativeDllPath: "valheim-party-hub/src/ValheimPartyHub/bin/Release/net48/ValheimPartyHub.dll",
                ExpectedGuid: "com.nharder.valheimpartyhub",
                ExpectedVersion: "1.1.0",
                RpcPrefix: "PHUB_",
                ZdoPrefix: null,
                IconAtlasTypeName: "PartyHubIconAtlas",
                ForbidGenericQueue: true,
                ForbidMIconsWrite: true,
                AllowHeadlessPairedIsDedicated: false)
        };

        private static readonly HashSet<string> VanillaZdoStringKeys = new HashSet<string>(StringComparer.Ordinal)
        {
            "state",
            "creator",
            "playerID",
            "playerName",
            "dead",
            "health",
            "max_health",
            "owner",
            "addedDefaultItems",
            "tag",
            "text"
        };

        [Fact]
        public void Invariant01_AllFiveReleaseDllsExist_WithExactPluginGuidsAndPhase3Versions()
        {
            string root = LocateWorkspaceRoot();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"Compiled Release DLL missing for {spec.ModId}: {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<TypeDefinition> types = CollectAllTypes(asm.MainModule);

                CustomAttribute? pluginAttr = types
                    .SelectMany(t => t.CustomAttributes)
                    .FirstOrDefault(a => a.AttributeType.FullName == "BepInEx.BepInPlugin");

                Assert.NotNull(pluginAttr);
                Assert.True(pluginAttr!.ConstructorArguments.Count >= 3, $"{spec.ModId} [BepInPlugin] missing args.");

                string actualGuid = pluginAttr.ConstructorArguments[0].Value as string ?? string.Empty;
                string actualVersion = pluginAttr.ConstructorArguments[2].Value as string ?? string.Empty;

                Assert.Equal(spec.ExpectedGuid, actualGuid);
                Assert.Equal(spec.ExpectedVersion, actualVersion);
            }
        }

        [Fact]
        public void Invariant02_DisjointRpcPrefixesAcrossAllFiveDlls_ZeroCollisions()
        {
            string root = LocateWorkspaceRoot();
            var globalRpcOwners = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                HashSet<string> modRpcs = ExtractRegisteredRpcNames(asm.MainModule);

                if (modRpcs.Count == 0)
                {
                    errors.Add($"{spec.ModId}: No registered RPC names discovered via ZRoutedRpc.Register / NetworkManager.AddRPC.");
                    continue;
                }

                foreach (string rpcName in modRpcs)
                {
                    if (!rpcName.StartsWith(spec.RpcPrefix, StringComparison.Ordinal))
                    {
                        errors.Add($"{spec.ModId}: RPC '{rpcName}' violates required prefix '{spec.RpcPrefix}'.");
                    }

                    if (globalRpcOwners.TryGetValue(rpcName, out string? existingOwner))
                    {
                        errors.Add($"RPC collision: '{rpcName}' registered in both {existingOwner} and {spec.ModId}.");
                    }
                    else
                    {
                        globalRpcOwners[rpcName] = spec.ModId;
                    }
                }
            }

            Assert.True(errors.Count == 0, "Disjoint RPC prefix audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant03_DisjointZdoKeyPrefixes_AndPartyHubZeroZdoWrites()
        {
            string root = LocateWorkspaceRoot();
            var globalZdoOwners = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                if (spec.ModId == "PartyHub")
                {
                    foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                    {
                        if (!method.HasBody) continue;
                        foreach (Instruction instr in method.Body.Instructions)
                        {
                            if (instr.Operand is MethodReference mr)
                            {
                                string decl = mr.DeclaringType?.FullName ?? string.Empty;
                                if ((decl == "ZDO" && mr.Name == "Set") ||
                                    (decl == "ZDOMan" && (mr.Name == "CreateNewZDO" || mr.Name == "DestroyZDO")))
                                {
                                    errors.Add($"PartyHub forbidden ZDO write/lifecycle call '{decl}::{mr.Name}' in {method.FullName}.");
                                }
                            }
                        }
                    }

                    continue;
                }

                HashSet<string> customKeys = ExtractCustomZdoKeys(asm.MainModule);
                if (customKeys.Count == 0)
                {
                    errors.Add($"{spec.ModId}: Expected custom ZDO keys with prefix '{spec.ZdoPrefix}' but found none.");
                    continue;
                }

                foreach (string key in customKeys)
                {
                    if (!key.StartsWith(spec.ZdoPrefix!, StringComparison.Ordinal))
                    {
                        errors.Add($"{spec.ModId}: Custom ZDO key '{key}' violates required prefix '{spec.ZdoPrefix}'.");
                    }

                    if (globalZdoOwners.TryGetValue(key, out string? existingOwner))
                    {
                        errors.Add($"ZDO key collision: '{key}' used in both {existingOwner} and {spec.ModId}.");
                    }
                    else
                    {
                        globalZdoOwners[key] = spec.ModId;
                    }
                }
            }

            Assert.True(errors.Count == 0, "Disjoint ZDO prefix / PartyHub zero-ZDO audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant04_ZeroUnguardedZNetIsDedicatedAuthorityMisuseAcrossAllFiveDlls()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    bool callsIsDedicated = false;
                    bool callsIsHeadless = false;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr)
                        {
                            string decl = mr.DeclaringType?.FullName ?? string.Empty;
                            if (decl == "ZNet" && mr.Name == "IsDedicated")
                            {
                                callsIsDedicated = true;
                            }
                            else if (decl == "Jotunn.Managers.GUIManager" && mr.Name == "IsHeadless")
                            {
                                callsIsHeadless = true;
                            }
                        }
                    }

                    if (!callsIsDedicated) continue;

                    if (!spec.AllowHeadlessPairedIsDedicated)
                    {
                        errors.Add($"{spec.ModId}: Forbidden ZNet::IsDedicated() call in {method.FullName}.");
                    }
                    else if (!callsIsHeadless)
                    {
                        errors.Add($"{spec.ModId}: Unguarded ZNet::IsDedicated() without GUIManager::IsHeadless() in {method.FullName}.");
                    }
                }
            }

            Assert.True(errors.Count == 0, "ZNet::IsDedicated() authority misuse audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant05_ZeroLowercaseOnGroundAnimatorTypoAcrossAllFiveDlls()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.OpCode == OpCodes.Ldstr &&
                            instr.Operand is string s &&
                            string.Equals(s, "onground", StringComparison.Ordinal))
                        {
                            errors.Add($"{spec.ModId}: Lowercase 'onground' animator typo in {method.FullName} at IL_{instr.Offset:X4}.");
                        }
                    }
                }
            }

            Assert.True(errors.Count == 0, "Lowercase 'onground' typo audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant06_ZeroClapInvalidEmoteLiteralAcrossAllFiveDlls()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.OpCode == OpCodes.Ldstr &&
                            instr.Operand is string s &&
                            string.Equals(s.Trim(), "clap", StringComparison.OrdinalIgnoreCase))
                        {
                            errors.Add($"{spec.ModId}: Invalid Valheim 1.0 emote literal '{s}' in {method.FullName} at IL_{instr.Offset:X4}.");
                        }
                    }
                }
            }

            Assert.True(errors.Count == 0, "Invalid 'clap' emote audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant07_ZeroGenericQueueInFloodDeathrunAndPartyHub()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods.Where(m => m.ForbidGenericQueue))
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                foreach (TypeDefinition type in CollectAllTypes(asm.MainModule))
                {
                    CheckQueueTypeRef(type.BaseType, $"{spec.ModId}:{type.FullName} (BaseType)", errors);

                    foreach (FieldDefinition f in type.Fields)
                    {
                        CheckQueueTypeRef(f.FieldType, $"{spec.ModId}:{type.FullName}.{f.Name} (Field)", errors);
                    }

                    foreach (PropertyDefinition p in type.Properties)
                    {
                        CheckQueueTypeRef(p.PropertyType, $"{spec.ModId}:{type.FullName}.{p.Name} (Property)", errors);
                    }

                    foreach (MethodDefinition m in type.Methods)
                    {
                        CheckQueueTypeRef(m.ReturnType, $"{spec.ModId}:{m.FullName} (ReturnType)", errors);
                        foreach (ParameterDefinition param in m.Parameters)
                        {
                            CheckQueueTypeRef(param.ParameterType, $"{spec.ModId}:{m.FullName} (Param {param.Name})", errors);
                        }

                        if (!m.HasBody) continue;

                        foreach (VariableDefinition v in m.Body.Variables)
                        {
                            CheckQueueTypeRef(v.VariableType, $"{spec.ModId}:{m.FullName} (Local {v.Index})", errors);
                        }

                        foreach (Instruction instr in m.Body.Instructions)
                        {
                            switch (instr.Operand)
                            {
                                case TypeReference tr:
                                    CheckQueueTypeRef(tr, $"{spec.ModId}:{m.FullName} IL_{instr.Offset:X4}", errors);
                                    break;
                                case MethodReference mr:
                                    CheckQueueTypeRef(mr.DeclaringType, $"{spec.ModId}:{m.FullName} IL_{instr.Offset:X4}", errors);
                                    CheckQueueTypeRef(mr.ReturnType, $"{spec.ModId}:{m.FullName} IL_{instr.Offset:X4}", errors);
                                    break;
                                case FieldReference fr:
                                    CheckQueueTypeRef(fr.DeclaringType, $"{spec.ModId}:{m.FullName} IL_{instr.Offset:X4}", errors);
                                    CheckQueueTypeRef(fr.FieldType, $"{spec.ModId}:{m.FullName} IL_{instr.Offset:X4}", errors);
                                    break;
                            }
                        }
                    }
                }
            }

            Assert.True(errors.Count == 0, "Zero System.Collections.Generic.Queue<T> audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant08_ZeroTimeScaleMutationAcrossAllFiveDlls()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr &&
                            mr.DeclaringType?.FullName == "UnityEngine.Time" &&
                            mr.Name == "set_timeScale")
                        {
                            errors.Add($"{spec.ModId}: Forbidden UnityEngine.Time::set_timeScale mutation in {method.FullName}.");
                        }
                    }
                }
            }

            Assert.True(errors.Count == 0, "Time::set_timeScale mutation audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant09_AllFiveIconAtlasesHeadlessGuarded_AndZeroMIconsWritesInFourMods()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<TypeDefinition> allTypes = CollectAllTypes(asm.MainModule);

                TypeDefinition? atlasType = allTypes.FirstOrDefault(t => t.Name == spec.IconAtlasTypeName);
                if (atlasType == null)
                {
                    errors.Add($"{spec.ModId}: Expected IconAtlas type '{spec.IconAtlasTypeName}' not found.");
                }
                else
                {
                    bool refsIsHeadless = false;
                    bool refsHideFlags = false;

                    foreach (MethodDefinition m in atlasType.Methods)
                    {
                        if (!m.HasBody) continue;
                        foreach (Instruction instr in m.Body.Instructions)
                        {
                            if (instr.Operand is MethodReference mr)
                            {
                                string decl = mr.DeclaringType?.FullName ?? string.Empty;
                                if (decl == "Jotunn.Managers.GUIManager" && mr.Name == "IsHeadless")
                                {
                                    refsIsHeadless = true;
                                }
                                else if (decl == "UnityEngine.Object" && mr.Name == "set_hideFlags")
                                {
                                    refsHideFlags = true;
                                }
                            }
                        }
                    }

                    if (!refsIsHeadless)
                    {
                        errors.Add($"{spec.ModId}: {spec.IconAtlasTypeName} does not reference GUIManager::IsHeadless().");
                    }

                    if (!refsHideFlags)
                    {
                        errors.Add($"{spec.ModId}: {spec.IconAtlasTypeName} does not set Object::hideFlags (HideFlags.HideAndDontSave).");
                    }
                }

                if (spec.ForbidMIconsWrite)
                {
                    foreach (MethodDefinition m in CollectAllMethods(asm.MainModule))
                    {
                        if (!m.HasBody) continue;
                        foreach (Instruction instr in m.Body.Instructions)
                        {
                            if (instr.OpCode == OpCodes.Stfld &&
                                instr.Operand is FieldReference fr &&
                                fr.Name == "m_icons")
                            {
                                errors.Add($"{spec.ModId}: Forbidden write to '{fr.DeclaringType?.FullName}::m_icons' in {m.FullName}.");
                            }
                        }
                    }
                }
            }

            Assert.True(errors.Count == 0, "IconAtlas headless / m_icons audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant10_StrictAppDomainBusKeyParity_AndPartyHubNeverWritesActiveGamemode()
        {
            string root = LocateWorkspaceRoot();
            string[] requiredKeys =
            {
                "ValheimPartyMods.ActiveGamemode",
                "ValheimPartyMods.Providers",
                "ValheimPartyMods.OnRoundCompleted"
            };
            var errors = new List<string>();

            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                HashSet<string> allStrings = CollectAllStringLiteralsAndConstants(asm.MainModule);
                foreach (string key in requiredKeys)
                {
                    if (!allStrings.Contains(key))
                    {
                        errors.Add($"{spec.ModId}: Missing required AppDomain bus key literal '{key}'.");
                    }
                }

                if (spec.ModId == "PartyHub")
                {
                    foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                    {
                        if (!method.HasBody) continue;
                        var instructions = method.Body.Instructions;
                        for (int i = 0; i < instructions.Count; i++)
                        {
                            if (instructions[i].Operand is MethodReference mr &&
                                mr.DeclaringType?.FullName == "System.AppDomain" &&
                                mr.Name == "SetData")
                            {
                                // Inspect every ldstr pushed between get_CurrentDomain() and SetData()
                                for (int j = i - 1; j >= 0 && j >= i - 16; j--)
                                {
                                    if (instructions[j].Operand is MethodReference prevMr &&
                                        prevMr.DeclaringType?.FullName == "System.AppDomain" &&
                                        prevMr.Name == "get_CurrentDomain")
                                    {
                                        break;
                                    }

                                    if (instructions[j].OpCode == OpCodes.Ldstr &&
                                        instructions[j].Operand is string keyLiteral &&
                                        string.Equals(keyLiteral, "ValheimPartyMods.ActiveGamemode", StringComparison.Ordinal))
                                    {
                                        errors.Add($"PartyHub: Forbidden AppDomain::SetData('ValheimPartyMods.ActiveGamemode', ...) in {method.FullName}.");
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Assert.True(errors.Count == 0, "AppDomain bus key parity audit failed:\n" + string.Join("\n", errors));
        }

        [Fact]
        public void Invariant12_AllAssemblyReferencesInAllFiveDlls_ResolveToRealValheim10ManagedOrBepInExDlls()
        {
            string root = LocateWorkspaceRoot();
            string managedDir = Path.Combine(root, ".valheim-server", "valheim_server_Data", "Managed");
            if (!Directory.Exists(managedDir))
            {
                return;
            }

            var availableDllNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
            {
                "BepInEx",
                "0Harmony",
                "Jotunn"
            };

            foreach (string dll in Directory.GetFiles(managedDir, "*.dll", SearchOption.TopDirectoryOnly))
            {
                availableDllNames.Add(Path.GetFileNameWithoutExtension(dll));
            }

            var errors = new List<string>();
            foreach (ModArtifactSpec spec in SuiteMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                foreach (AssemblyNameReference asmRef in asm.MainModule.AssemblyReferences)
                {
                    if (!availableDllNames.Contains(asmRef.Name))
                    {
                        errors.Add(
                            $"{spec.ModId}: Unresolvable AssemblyReference '{asmRef.Name} ({asmRef.Version})' " +
                            $"missing from Valheim 1.0 Managed/BepInEx runtime.");
                    }
                }
            }

            Assert.True(
                errors.Count == 0,
                "All 5 mod DLLs must only reference assemblies present in Valheim 1.0 Managed/BepInEx:\n" +
                string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // Mono.Cecil Static Inspection Helpers (Zero System.Reflection Loads)
        // -----------------------------------------------------------------

        private static string LocateWorkspaceRoot()
        {
            string? dir = AppContext.BaseDirectory;
            while (!string.IsNullOrEmpty(dir))
            {
                if (Directory.Exists(Path.Combine(dir, "valheim-prop-hunt")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-ttt")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-flood")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-deathrun")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-party-hub")))
                {
                    return dir;
                }

                DirectoryInfo? parent = Directory.GetParent(dir);
                dir = parent?.FullName;
            }

            throw new DirectoryNotFoundException(
                "Could not locate workspace root containing all 5 mod directories starting from " + AppContext.BaseDirectory);
        }

        private static AssemblyDefinition ReadAssemblyMetadataOnly(string dllPath)
        {
            return AssemblyDefinition.ReadAssembly(dllPath, new ReaderParameters
            {
                ReadSymbols = false,
                ReadingMode = ReadingMode.Deferred
            });
        }

        private static List<TypeDefinition> CollectAllTypes(ModuleDefinition module)
        {
            var result = new List<TypeDefinition>();
            void Visit(TypeDefinition type)
            {
                result.Add(type);
                foreach (TypeDefinition nested in type.NestedTypes)
                {
                    Visit(nested);
                }
            }

            foreach (TypeDefinition type in module.Types)
            {
                Visit(type);
            }

            return result;
        }

        private static IEnumerable<MethodDefinition> CollectAllMethods(ModuleDefinition module)
        {
            foreach (TypeDefinition type in CollectAllTypes(module))
            {
                foreach (MethodDefinition method in type.Methods)
                {
                    yield return method;
                }
            }
        }

        private static HashSet<string> ExtractRegisteredRpcNames(ModuleDefinition module)
        {
            var rpcs = new HashSet<string>(StringComparer.Ordinal);

            foreach (MethodDefinition method in CollectAllMethods(module))
            {
                if (!method.HasBody) continue;
                var instrs = method.Body.Instructions;

                for (int i = 0; i < instrs.Count; i++)
                {
                    if (instrs[i].Operand is not MethodReference mr) continue;
                    string decl = mr.DeclaringType?.Name ?? string.Empty;

                    bool isRpcRegister =
                        (decl == "ZRoutedRpc" && mr.Name == "Register") ||
                        (decl == "NetworkManager" && mr.Name == "AddRPC");

                    if (!isRpcRegister) continue;

                    string? rpcName = FindPrecedingRpcNameLiteral(instrs, i);
                    if (!string.IsNullOrWhiteSpace(rpcName))
                    {
                        rpcs.Add(rpcName!);
                    }
                }
            }

            return rpcs;
        }

        private static string? FindPrecedingRpcNameLiteral(
            Mono.Collections.Generic.Collection<Instruction> instrs,
            int callIndex)
        {
            for (int j = callIndex - 1; j >= 0 && j >= callIndex - 20; j--)
            {
                Instruction prev = instrs[j];
                if (prev.Operand is MethodReference prevMr)
                {
                    string decl = prevMr.DeclaringType?.Name ?? string.Empty;
                    if ((decl == "ZRoutedRpc" && prevMr.Name == "Register") ||
                        (decl == "NetworkManager" && prevMr.Name == "AddRPC"))
                    {
                        break;
                    }
                }

                if (prev.OpCode == OpCodes.Ldstr && prev.Operand is string s && !string.IsNullOrWhiteSpace(s))
                {
                    return s;
                }
            }

            return null;
        }

        private static HashSet<string> ExtractCustomZdoKeys(ModuleDefinition module)
        {
            var keys = new HashSet<string>(StringComparer.Ordinal);

            foreach (TypeDefinition type in CollectAllTypes(module))
            {
                // 1. Explicit *ZdoKeys constant registries (TttZdoKeys, FloodZdoKeys, DeathrunZdoKeys)
                if (type.Name.EndsWith("ZdoKeys", StringComparison.Ordinal))
                {
                    foreach (FieldDefinition field in type.Fields)
                    {
                        if (field.HasConstant && field.Constant is string s && !string.IsNullOrWhiteSpace(s))
                        {
                            keys.Add(s);
                        }
                    }
                }

                // 2. PropHuntState static hashed ZDO keys ("ph_*".GetStableHashCode())
                if (type.Name == "PropHuntState")
                {
                    foreach (MethodDefinition m in type.Methods)
                    {
                        if (!m.HasBody) continue;
                        var instrs = m.Body.Instructions;
                        for (int i = 1; i < instrs.Count; i++)
                        {
                            if (instrs[i].Operand is MethodReference mr &&
                                mr.Name == "GetStableHashCode" &&
                                instrs[i - 1].OpCode == OpCodes.Ldstr &&
                                instrs[i - 1].Operand is string hashedKey &&
                                !string.IsNullOrWhiteSpace(hashedKey))
                            {
                                keys.Add(hashedKey);
                            }
                        }
                    }
                }
            }

            // 3. Direct string-keyed ZDO::Set(string, non-string) calls across the entire assembly
            // (Skip ZDO::Set(string, string) lookback so string value literals like "Unknown" are never misclassified as ZDO keys;
            // all custom string-valued ZDO keys are already audited via *ZdoKeys registries above.)
            foreach (MethodDefinition method in CollectAllMethods(module))
            {
                if (!method.HasBody) continue;
                var instrs = method.Body.Instructions;
                for (int i = 0; i < instrs.Count; i++)
                {
                    if (instrs[i].Operand is MethodReference mr &&
                        mr.DeclaringType?.FullName == "ZDO" &&
                        mr.Name == "Set" &&
                        mr.Parameters.Count >= 2 &&
                        mr.Parameters[0].ParameterType.FullName == "System.String" &&
                        mr.Parameters[1].ParameterType.FullName != "System.String")
                    {
                        string? keyArg = FindPrecedingZdoKeyLiteral(instrs, i, maxLookback: 8);
                        if (!string.IsNullOrWhiteSpace(keyArg) && !VanillaZdoStringKeys.Contains(keyArg!))
                        {
                            keys.Add(keyArg!);
                        }
                    }
                }
            }

            return keys;
        }

        private static string? FindPrecedingZdoKeyLiteral(
            Mono.Collections.Generic.Collection<Instruction> instrs,
            int callIndex,
            int maxLookback)
        {
            for (int j = callIndex - 1; j >= 0 && j >= callIndex - maxLookback; j--)
            {
                if (instrs[j].Operand is MethodReference prevMr &&
                    prevMr.DeclaringType?.FullName == "ZDO" &&
                    prevMr.Name == "Set")
                {
                    break;
                }

                if (instrs[j].OpCode == OpCodes.Ldstr && instrs[j].Operand is string s)
                {
                    return s;
                }
            }

            return null;
        }

        private static HashSet<string> CollectAllStringLiteralsAndConstants(ModuleDefinition module)
        {
            var result = new HashSet<string>(StringComparer.Ordinal);
            foreach (TypeDefinition type in CollectAllTypes(module))
            {
                foreach (FieldDefinition field in type.Fields)
                {
                    if (field.HasConstant && field.Constant is string s)
                    {
                        result.Add(s);
                    }
                }

                foreach (MethodDefinition method in type.Methods)
                {
                    if (!method.HasBody) continue;
                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.OpCode == OpCodes.Ldstr && instr.Operand is string s)
                        {
                            result.Add(s);
                        }
                    }
                }
            }

            return result;
        }

        private static void CheckQueueTypeRef(TypeReference? tr, string context, List<string> errors)
        {
            if (tr == null) return;

            if (tr is GenericInstanceType git)
            {
                if (git.ElementType.FullName == "System.Collections.Generic.Queue`1")
                {
                    errors.Add($"Forbidden System.Collections.Generic.Queue`1 reference at {context} ({git.FullName}).");
                }

                foreach (TypeReference ga in git.GenericArguments)
                {
                    CheckQueueTypeRef(ga, context, errors);
                }

                return;
            }

            if (tr is TypeSpecification spec)
            {
                CheckQueueTypeRef(spec.ElementType, context, errors);
                return;
            }

            if (tr.FullName == "System.Collections.Generic.Queue`1")
            {
                errors.Add($"Forbidden System.Collections.Generic.Queue`1 reference at {context}.");
            }
        }
    }
}
