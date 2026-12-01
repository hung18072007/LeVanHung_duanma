"use client";

import { useParams } from "next/navigation";

import { ProfileView } from "@/components/profile/ProfileView";

export default function UserProfileByUsernamePage() {
  const params = useParams<{ username: string }>();
  return <ProfileView username={params.username} />;
}
